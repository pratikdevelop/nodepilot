import pytest

from app.rpc import NodeRpcError, READ_ONLY_METHODS, collect_node_status_payload, parse_rpc_endpoint

@pytest.mark.parametrize("url", [
    "http://bitcoin.example.com:8332",
    "https://localhost:8332",
    "https://127.0.0.1:8332",
    "https://10.0.0.8:8332",
    "https://192.168.1.5:8332",
    "https://169.254.169.254/latest/meta-data",
    "https://bitcoin.example.com/?next=http://127.0.0.1",
    "https://user:pass@bitcoin.example.com:8332",
    "https://bitcoin.example.com:99999",
])
def test_rejects_unsafe_rpc_endpoints(url):
    with pytest.raises(NodeRpcError):
        parse_rpc_endpoint(url)

def test_accepts_https_public_hostname_shape():
    url, host, port = parse_rpc_endpoint("https://btc-node.example.com:443/")
    assert url == "https://btc-node.example.com:443/"
    assert host == "btc-node.example.com"
    assert port == 443

def test_read_only_method_allowlist_blocks_mutating_methods():
    assert "getblockchaininfo" in READ_ONLY_METHODS
    assert "sendtoaddress" not in READ_ONLY_METHODS
    assert "stop" not in READ_ONLY_METHODS

def valid_status_payload():
    return (
        {
            "blocks": 850000,
            "headers": 850000,
            "chain": "main",
            "verificationprogress": 1.0,
            "initialblockdownload": False,
        },
        {"connections_in": 2, "connections_out": 8, "version": 280000},
        [{"id": 1}, {"id": 2}],
        42,
    )


def test_collects_only_validated_status_metrics():
    blockchain, network, peers, latency = valid_status_payload()
    result = collect_node_status_payload(blockchain, network, peers, latency)

    assert result["block_height"] == 850000
    assert result["headers"] == 850000
    assert result["peer_count"] == 2
    assert result["chain"] == "main"
    assert result["initial_block_download"] is False
    assert result["verification_progress"] == 1.0


@pytest.mark.parametrize("bad_value", [-1, True, "850000", 850000.5])
def test_rejects_invalid_block_height(bad_value):
    blockchain, network, peers, latency = valid_status_payload()
    blockchain["blocks"] = bad_value

    with pytest.raises(NodeRpcError):
        collect_node_status_payload(blockchain, network, peers, latency)


@pytest.mark.parametrize("bad_value", [-0.1, 1.1, True, "0.9", float("nan"), float("inf")])
def test_rejects_invalid_verification_progress(bad_value):
    blockchain, network, peers, latency = valid_status_payload()
    blockchain["verificationprogress"] = bad_value

    with pytest.raises(NodeRpcError):
        collect_node_status_payload(blockchain, network, peers, latency)


def test_rejects_non_boolean_initial_sync_flag():
    blockchain, network, peers, latency = valid_status_payload()
    blockchain["initialblockdownload"] = "false"

    with pytest.raises(NodeRpcError):
        collect_node_status_payload(blockchain, network, peers, latency)


def test_rejects_malformed_peer_entries():
    blockchain, network, peers, latency = valid_status_payload()
    peers.append("unexpected-peer-string")

    with pytest.raises(NodeRpcError):
        collect_node_status_payload(blockchain, network, peers, latency)


def test_rejects_negative_network_counters():
    blockchain, network, peers, latency = valid_status_payload()
    network["connections_out"] = -1

    with pytest.raises(NodeRpcError):
        collect_node_status_payload(blockchain, network, peers, latency)
