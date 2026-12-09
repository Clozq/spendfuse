"""SpendFuse MCP server: an AI agent asks the fuse *before* it spends.

Speaks MCP over stdio (newline-delimited JSON-RPC 2.0). Tools:
  - check_budget(estimated_usd_per_hour, estimated_hours?, purpose)
        -> allow | allow_with_warning | deny, with reasons
  - fuse_status() -> the latest fuse snapshot

Fail-closed: if the fuse status is missing or stale, check_budget denies.
An agent that cannot prove the budget is healthy should not provision.
Every decision is appended to a JSONL ledger for audit.
"""
from __future__ import annotations

import json
import sys
import time
from typing import Callable, Dict, IO, Optional

from . import __version__

PROTOCOL_VERSION = "2025-06-18"
STALE_AFTER_SECONDS = 15 * 60
WARN_FRACTION = 0.8

StatusProvider = Callable[[], Optional[Dict[str, object]]]


def file_status_provider(path: str) -> StatusProvider:
    def _read() -> Optional[Dict[str, object]]:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None
    return _read


def dynamo_status_provider(table_name: str, client) -> StatusProvider:
    """Live status from a deployed fuse's DynamoDB table (needs dynamodb:Query)."""
    from .state import DynamoState

    def _read() -> Optional[Dict[str, object]]:
        try:
            state = DynamoState(table_name, client, load=False)
            for _, value in state._query("status"):
                return json.loads(value) if value else None
        except Exception:  # unreachable table == no status == fail closed
            return None
        return None
    return _read


def decide(status: Optional[Dict[str, object]], estimated_usd_per_hour: float,
           estimated_hours: float = 1.0, now: Optional[float] = None) -> Dict[str, object]:
    """Pure decision function. Easy to test, easy to audit."""
    now = time.time() if now is None else now
    if estimated_usd_per_hour < 0 or estimated_hours <= 0:
        return {"decision": "deny", "reasons": ["invalid estimate"]}
    if not status:
        return {"decision": "deny",
                "reasons": ["no fuse status available — is SpendFuse deployed and running?"]}
    age = now - float(status.get("updated_at", 0))  # type: ignore[arg-type]
    if age > STALE_AFTER_SECONDS:
        return {"decision": "deny",
                "reasons": [f"fuse status is stale ({int(age // 60)} min old); refusing to guess"]}
    if status.get("tripped"):
        return {"decision": "deny",
                "reasons": [f"fuse is tripped ({status.get('trip_reason') or 'unknown'}); "
                            "a human must re-arm it (`spendfuse rearm`) before new spend"]}

    reasons = []
    degraded = status.get("degraded") or []
    if degraded:
        # partial visibility: the rate may be underestimated, so never a clean allow
        reasons.append(f"fuse is degraded ({len(degraded)} issue(s)); "  # type: ignore[arg-type]
                       "the spend estimate may be incomplete")
    current = float(status.get("usd_per_hour_estimate", 0.0))  # type: ignore[arg-type]
    cap = float(status["hourly_velocity_cap"])  # type: ignore[arg-type]
    projected_rate = current + estimated_usd_per_hour
    decision = "allow_with_warning" if degraded else "allow"
    if projected_rate >= cap:
        return {"decision": "deny", "projected_usd_per_hour": round(projected_rate, 2),
                "reasons": [f"projected rate ${projected_rate:.2f}/hr would reach the "
                            f"velocity cap ${cap:.2f}/hr — this would trip the fuse"]}
    if projected_rate >= cap * WARN_FRACTION:
        decision = "allow_with_warning"
        reasons.append(f"projected rate ${projected_rate:.2f}/hr is above "
                       f"{int(WARN_FRACTION * 100)}% of the ${cap:.2f}/hr cap")

    mtd = status.get("month_to_date")
    if mtd is not None:
        monthly_cap = float(status["monthly_cap"])  # type: ignore[arg-type]
        projected_total = float(mtd) + estimated_usd_per_hour * estimated_hours  # type: ignore[arg-type]
        if projected_total >= monthly_cap:
            return {"decision": "deny", "projected_month_total": round(projected_total, 2),
                    "reasons": [f"projected month total ${projected_total:.2f} would reach "
                                f"the monthly cap ${monthly_cap:.2f}"]}
        if projected_total >= monthly_cap * WARN_FRACTION:
            decision = "allow_with_warning"
            reasons.append(f"projected month total ${projected_total:.2f} is above "
                           f"{int(WARN_FRACTION * 100)}% of the monthly cap")

    if not reasons:
        reasons.append("within budget")
    return {"decision": decision, "projected_usd_per_hour": round(projected_rate, 2),
            "reasons": reasons}


TOOLS = [
    {
        "name": "check_budget",
        "description": (
            "Ask SpendFuse whether a planned cloud action fits the budget BEFORE doing it. "
            "Call this before provisioning or scaling any paid cloud resource. "
            "Respect a 'deny' decision: do not provision, and tell the user why."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "estimated_usd_per_hour": {
                    "type": "number",
                    "description": "Estimated added spend rate of the action, in USD/hour.",
                },
                "estimated_hours": {
                    "type": "number",
                    "description": "How long it will run. Default 1.",
                },
                "purpose": {
                    "type": "string",
                    "description": "What you are about to do, e.g. 'launch 2x g5.xlarge for training'.",
                },
            },
            "required": ["estimated_usd_per_hour", "purpose"],
        },
    },
    {
        "name": "fuse_status",
        "description": ("Current SpendFuse status: estimated spend rate, caps, "
                        "and whether the fuse is tripped."),
        "inputSchema": {"type": "object", "properties": {}},
    },
]


class McpServer:
    def __init__(self, status_provider: StatusProvider, ledger_path: Optional[str] = None,
                 clock: Callable[[], float] = time.time) -> None:
        self._status = status_provider
        self._ledger = ledger_path
        self._clock = clock

    def handle(self, msg: Dict[str, object]) -> Optional[Dict[str, object]]:
        """Return a JSON-RPC response, or None for notifications."""
        method = msg.get("method")
        msg_id = msg.get("id")
        if msg_id is None:  # notification, e.g. notifications/initialized
            return None
        try:
            result = self._dispatch(str(method), msg.get("params") or {})  # type: ignore[arg-type]
            return {"jsonrpc": "2.0", "id": msg_id, "result": result}
        except _RpcError as err:
            return {"jsonrpc": "2.0", "id": msg_id,
                    "error": {"code": err.code, "message": str(err)}}

    def _dispatch(self, method: str, params: Dict[str, object]) -> Dict[str, object]:
        if method == "initialize":
            return {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "spendfuse", "version": __version__},
                "instructions": "Call check_budget before provisioning paid cloud resources.",
            }
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": TOOLS}
        if method == "tools/call":
            return self._call_tool(str(params.get("name")), params.get("arguments") or {})  # type: ignore[arg-type]
        raise _RpcError(-32601, f"method not found: {method}")

    def _call_tool(self, name: str, args: Dict[str, object]) -> Dict[str, object]:
        status = self._status()
        if name == "fuse_status":
            payload: Dict[str, object] = status or {"error": "no fuse status available"}
            return _text_result(payload, is_error=status is None)
        if name == "check_budget":
            try:
                rate = float(args["estimated_usd_per_hour"])  # type: ignore[arg-type]
                hours = float(args.get("estimated_hours", 1.0))  # type: ignore[arg-type]
            except (KeyError, TypeError, ValueError):
                return _text_result({"decision": "deny",
                                     "reasons": ["estimated_usd_per_hour must be a number"]},
                                    is_error=True)
            verdict = decide(status, rate, hours, now=self._clock())
            verdict["purpose"] = str(args.get("purpose", ""))
            self._log(verdict, rate, hours)
            return _text_result(verdict)
        raise _RpcError(-32602, f"unknown tool: {name}")

    def _log(self, verdict: Dict[str, object], rate: float, hours: float) -> None:
        if not self._ledger:
            return
        entry = {"ts": self._clock(), "rate": rate, "hours": hours, **verdict}
        with open(self._ledger, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")

    def serve(self, stdin: IO[str] = sys.stdin, stdout: IO[str] = sys.stdout) -> None:
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                resp: Optional[Dict[str, object]] = {
                    "jsonrpc": "2.0", "id": None,
                    "error": {"code": -32700, "message": "parse error"}}
            else:
                resp = self.handle(msg)
            if resp is not None:
                stdout.write(json.dumps(resp) + "\n")
                stdout.flush()


class _RpcError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def _text_result(payload: Dict[str, object], is_error: bool = False) -> Dict[str, object]:
    return {"content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
            "structuredContent": payload, "isError": is_error}
