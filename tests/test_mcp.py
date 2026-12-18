"""Tests for the SyncDub MCP JSON-RPC 2.0 server."""

import json

import pytest

from syncdub.mcp_server import handle_jsonrpc_message


@pytest.mark.asyncio
async def test_mcp_initialize_and_list_tools():
    init_resp = await handle_jsonrpc_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init_resp is not None
    assert init_resp["result"]["serverInfo"]["name"] == "syncdub"

    list_resp = await handle_jsonrpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert list_resp is not None
    names = {t["name"] for t in list_resp["result"]["tools"]}
    assert {"syncdub_doctor", "syncdub_extract", "syncdub_render", "syncdub_list_voices"} == names


@pytest.mark.asyncio
async def test_mcp_call_doctor_and_unknown_tool():
    resp = await handle_jsonrpc_message({
        "jsonrpc": "2.0",
        "id": 3,
        "method": "tools/call",
        "params": {"name": "syncdub_doctor", "arguments": {}},
    })
    assert resp is not None
    assert resp["result"]["isError"] is False
    payload = json.loads(resp["result"]["content"][0]["text"])
    names = {p["name"] for p in payload["providers"]}
    assert "edge-tts" in names
    assert "demucs" in names

    err_resp = await handle_jsonrpc_message({
        "jsonrpc": "2.0",
        "id": 4,
        "method": "tools/call",
        "params": {"name": "nonexistent_tool", "arguments": {}},
    })
    assert err_resp is not None
    assert err_resp["result"]["isError"] is True
