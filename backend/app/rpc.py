import asyncio
import ipaddress
import math
import socket
import time
from urllib.parse import urlsplit, urlunsplit

import httpx

READ_ONLY_METHODS = frozenset({
    "getblockchaininfo",
    "getnetworkinfo",
    "getpeerinfo",
    "getmempoolinfo",
    "getuptime",
})

class NodeRpcError(Exception):
    """A safe, user-displayable Bitcoin Core RPC failure."""

def parse_rpc_endpoint(raw_url: str) -> tuple[str, str, int]:
    try:
        parts = urlsplit(raw_url)
        port = parts.port or 443
    except ValueError as exc:
        raise NodeRpcError("The RPC endpoint URL is invalid.") from exc

    if parts.scheme.lower() != "https":
        raise NodeRpcError("RPC endpoints must use HTTPS. Put Bitcoin Core behind a TLS reverse proxy or private HTTPS gateway.")
    if not parts.hostname or parts.username or parts.password:
        raise NodeRpcError("Use an HTTPS endpoint hostname and provide RPC credentials in the separate username/password fields.")
    if parts.query or parts.fragment:
        raise NodeRpcError("RPC endpoint URLs cannot include query strings or fragments.")
    if not 1 <= port <= 65535:
        raise NodeRpcError("The RPC endpoint port is invalid.")

    host = parts.hostname.rstrip(".").lower()
    try:
        literal = ipaddress.ip_address(host)
        if not literal.is_global:
            raise NodeRpcError("Private, loopback, link-local and reserved IP addresses are not permitted as RPC destinations.")
    except ValueError:
        if host in {"localhost", "localhost.localdomain"} or "." not in host:
            raise NodeRpcError("Use a fully qualified public hostname for the RPC endpoint.")

    path = parts.path or "/"
    clean_url = urlunsplit(("https", parts.netloc, path, "", ""))
    return clean_url, host, port

async def validate_public_destination(host: str, port: int) -> None:
    try:
        ipaddress.ip_address(host)
        return
    except ValueError:
        pass

    loop = asyncio.get_running_loop()
    try:
        records = await loop.getaddrinfo(
            host, port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP
        )
    except (socket.gaierror, OSError) as exc:
        raise NodeRpcError("The RPC hostname could not be resolved from the NodePilot worker.") from exc

    addresses = {record[4][0].split("%", 1)[0] for record in records}
    if not addresses:
        raise NodeRpcError("The RPC hostname did not resolve to an IP address.")
    for address in addresses:
        try:
            parsed = ipaddress.ip_address(address)
        except ValueError as exc:
            raise NodeRpcError("The RPC hostname returned an invalid address.") from exc
        if not parsed.is_global:
            raise NodeRpcError("The RPC hostname resolves to a private, loopback, link-local or reserved address.")

async def rpc_call(
    endpoint: str,
    username: str,
    password: str,
    method: str,
    params: list | None = None,
) -> tuple[object, int]:
    if method not in READ_ONLY_METHODS:
        raise NodeRpcError("This RPC method is not in NodePilot's read-only allowlist.")

    clean_url, host, port = parse_rpc_endpoint(endpoint)
    await validate_public_destination(host, port)

    payload = {
        "jsonrpc": "1.0",
        "id": "nodepilot",
        "method": method,
        "params": params or [],
    }
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(
            auth=httpx.BasicAuth(username, password),
            timeout=httpx.Timeout(12.0, connect=5.0),
            verify=True,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            response = await client.post(
                clean_url,
                json=payload,
                headers={"Content-Type": "application/json"},
            )
    except httpx.TimeoutException as exc:
        raise NodeRpcError("Bitcoin Core RPC timed out.") from exc
    except httpx.RequestError as exc:
        raise NodeRpcError("Could not connect to the Bitcoin Core RPC endpoint.") from exc

    latency_ms = int((time.perf_counter() - started) * 1000)
    if response.is_redirect:
        raise NodeRpcError("RPC endpoint redirects are not allowed.")
    try:
        body = response.json()
    except ValueError as exc:
        raise NodeRpcError("The RPC endpoint returned an invalid JSON response.") from exc

    if not isinstance(body, dict):
        raise NodeRpcError("The RPC endpoint returned an unexpected response shape.")
    if response.status_code >= 400 or body.get("error"):
        # Do not reflect remote response bodies; they may contain internal details.
        raise NodeRpcError("Bitcoin Core rejected the RPC request. Check credentials and read-only RPC permissions.")
    if "result" not in body:
        raise NodeRpcError("The RPC endpoint response did not contain a result.")
    return body["result"], latency_ms

def _non_negative_int(data: dict, field: str, default: int = 0) -> int:
    value = data.get(field, default)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise NodeRpcError("Bitcoin Core returned an invalid numeric status field.")
    return value


def collect_node_status_payload(blockchain: object, network: object, peers: object, latency: int) -> dict:
    """Validate untrusted RPC result payloads before exposing metrics to the API."""
    if not isinstance(blockchain, dict) or not isinstance(network, dict) or not isinstance(peers, list):
        raise NodeRpcError("Bitcoin Core returned an unexpected status response.")
    if any(not isinstance(peer, dict) for peer in peers):
        raise NodeRpcError("Bitcoin Core returned an unexpected peer status response.")

    chain = blockchain.get("chain")
    progress = blockchain.get("verificationprogress")
    initial_download = blockchain.get("initialblockdownload", False)
    if not isinstance(chain, str) or not chain.strip():
        raise NodeRpcError("Bitcoin Core returned an invalid chain identifier.")
    if (
        isinstance(progress, bool)
        or not isinstance(progress, (int, float))
        or not math.isfinite(progress)
        or not 0.0 <= progress <= 1.0
    ):
        raise NodeRpcError("Bitcoin Core returned an invalid verification progress value.")
    if not isinstance(initial_download, bool):
        raise NodeRpcError("Bitcoin Core returned an invalid initial sync status.")
    if isinstance(latency, bool) or not isinstance(latency, int) or latency < 0:
        raise NodeRpcError("Bitcoin Core returned an invalid RPC latency value.")

    return {
        "block_height": _non_negative_int(blockchain, "blocks"),
        "headers": _non_negative_int(blockchain, "headers"),
        "peer_count": len(peers),
        "chain": chain.strip()[:32],
        "verification_progress": float(progress),
        "initial_block_download": initial_download,
        "connections_in": _non_negative_int(network, "connections_in"),
        "connections_out": _non_negative_int(network, "connections_out"),
        "version": _non_negative_int(network, "version"),
        "latency_ms": latency,
    }


async def collect_node_status(endpoint: str, username: str, password: str) -> dict:
    blockchain, latency = await rpc_call(endpoint, username, password, "getblockchaininfo")
    network, _ = await rpc_call(endpoint, username, password, "getnetworkinfo")
    peers, _ = await rpc_call(endpoint, username, password, "getpeerinfo")
    return collect_node_status_payload(blockchain, network, peers, latency)
