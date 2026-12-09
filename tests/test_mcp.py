import io
import json

from spendfuse.mcp_server import McpServer, decide

NOW = 1_800_000_000.0


def status(**over):
    base = {"updated_at": NOW - 60, "usd_per_hour_estimate": 1.0, "hourly_velocity_cap": 5.0,
            "monthly_cap": 200.0, "month_to_date": 50.0, "tripped": False, "trip_reason": None}
    base.update(over)
    return base


# ---- pure decision function ----

def test_allow_within_budget():
    assert decide(status(), 1.0, 2, now=NOW)["decision"] == "allow"


def test_warn_near_velocity_cap():
    v = decide(status(), 3.0, now=NOW)  # 4.0 of 5.0 = 80%
    assert v["decision"] == "allow_with_warning"


def test_deny_when_it_would_trip_the_fuse():
    v = decide(status(), 4.5, now=NOW)
    assert v["decision"] == "deny" and "trip the fuse" in v["reasons"][0]


def test_deny_on_monthly_projection():
    v = decide(status(), 1.0, estimated_hours=200, now=NOW)  # 50 + 200 > 200
    assert v["decision"] == "deny" and "monthly cap" in v["reasons"][0]


def test_fail_closed_without_status():
    assert decide(None, 0.01, now=NOW)["decision"] == "deny"


def test_fail_closed_when_stale():
    v = decide(status(updated_at=NOW - 3600), 0.01, now=NOW)
    assert v["decision"] == "deny" and "stale" in v["reasons"][0]


def test_deny_while_tripped():
    v = decide(status(tripped=True, trip_reason="acceleration"), 0.01, now=NOW)
    assert v["decision"] == "deny" and "re-arm" in v["reasons"][0]


def test_deny_invalid_estimate():
    assert decide(status(), -1, now=NOW)["decision"] == "deny"


# ---- JSON-RPC protocol ----

def server(st=None, ledger=None):
    return McpServer(lambda: st if st is not None else status(), ledger_path=ledger,
                     clock=lambda: NOW)


def test_initialize_and_tools_list():
    s = server()
    init = s.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["serverInfo"]["name"] == "spendfuse"
    assert "tools" in init["result"]["capabilities"]
    tools = s.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert {t["name"] for t in tools["result"]["tools"]} == {"check_budget", "fuse_status"}


def test_notifications_get_no_response():
    assert server().handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_unknown_method_is_rpc_error():
    r = server().handle({"jsonrpc": "2.0", "id": 3, "method": "resources/list"})
    assert r["error"]["code"] == -32601


def test_check_budget_tool_call_and_ledger(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    r = server(ledger=str(ledger)).handle({
        "jsonrpc": "2.0", "id": 4, "method": "tools/call",
        "params": {"name": "check_budget",
                   "arguments": {"estimated_usd_per_hour": 4.5, "purpose": "launch 4x g5"}}})
    payload = r["result"]["structuredContent"]
    assert payload["decision"] == "deny" and payload["purpose"] == "launch 4x g5"
    assert json.loads(r["result"]["content"][0]["text"])["decision"] == "deny"
    entry = json.loads(ledger.read_text().strip())
    assert entry["decision"] == "deny" and entry["rate"] == 4.5


def test_check_budget_bad_args_denies():
    r = server().handle({"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                         "params": {"name": "check_budget",
                                    "arguments": {"estimated_usd_per_hour": "lots", "purpose": "x"}}})
    assert r["result"]["isError"] and r["result"]["structuredContent"]["decision"] == "deny"


def test_serve_over_stdio_round_trip():
    lines = "\n".join(json.dumps(m) for m in [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "fuse_status", "arguments": {}}},
    ]) + "\nnot json\n"
    out = io.StringIO()
    server().serve(io.StringIO(lines), out)
    responses = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [r.get("id") for r in responses] == [1, 2, None]
    assert responses[1]["result"]["structuredContent"]["hourly_velocity_cap"] == 5.0
    assert responses[2]["error"]["code"] == -32700
