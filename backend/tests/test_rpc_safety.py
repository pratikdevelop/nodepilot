import pytest

from app.rpc import NodeRpcError, READ_ONLY_METHODS, parse_rpc_endpoint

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
