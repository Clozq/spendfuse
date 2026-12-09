"""State: baselines, breach streaks, cooldowns, the fuse latch, status, audit log.

InMemoryState powers tests and the simulator. DynamoState is the same
interface over a single DynamoDB table (client injected; boto3 optional).
"""
from __future__ import annotations

import json
import time
from typing import Dict, List, Optional

from .events import AuditRecord


class InMemoryState:
    def __init__(self) -> None:
        self._baselines: Dict[str, float] = {}
        self._streaks: Dict[str, int] = {}
        self._last_trip: Dict[str, float] = {}
        self._latch: Optional[Dict[str, object]] = None
        self._status: Optional[Dict[str, object]] = None
        self.audit: List[AuditRecord] = []

    # --- baselines (trailing average $/hr per service) ---
    def get_baseline(self, service: str) -> Optional[float]:
        return self._baselines.get(service)

    def update_baseline(self, service: str, usd_per_hour: float, alpha: float = 0.05) -> None:
        """Exponential moving average; cheap stand-in for a 7-day trailing mean."""
        prev = self._baselines.get(service)
        self._baselines[service] = (
            usd_per_hour if prev is None else prev * (1 - alpha) + usd_per_hour * alpha
        )

    # --- acceleration streaks (consecutive breached windows per service) ---
    def bump_streak(self, service: str) -> int:
        self._streaks[service] = self._streaks.get(service, 0) + 1
        return self._streaks[service]

    def reset_streak(self, service: str) -> None:
        self._streaks[service] = 0

    # --- cooldowns: don't repeat the same thing within N minutes ---
    def in_cooldown(self, reason: str, cooldown_minutes: int, now: Optional[float] = None) -> bool:
        now = time.time() if now is None else now
        last = self._last_trip.get(reason)
        return last is not None and (now - last) < cooldown_minutes * 60

    def record_trip(self, reason: str, now: Optional[float] = None) -> None:
        self._last_trip[reason] = time.time() if now is None else now

    # --- the latch: a tripped fuse stays tripped until a human re-arms it ---
    def get_latch(self) -> Optional[Dict[str, object]]:
        return dict(self._latch) if self._latch else None

    def set_latch(self, reason: str, level: int, since: float, last_action: float,
                  widened: bool = False) -> None:
        self._latch = {"reason": reason, "level": int(level), "since": since,
                       "last_action": last_action, "widened": widened}

    def acted_on_since(self, since: float) -> set:
        """Resource ids already acted on (or planned, in dry-run) in this incident."""
        return {r.resource_id for r in self.audit if r.timestamp >= since}

    def clear_latch(self) -> None:
        self._latch = None

    # --- status snapshot (read by the MCP server) ---
    def put_status(self, status: Dict[str, object]) -> None:
        self._status = dict(status)

    def get_status(self) -> Optional[Dict[str, object]]:
        return dict(self._status) if self._status else None

    # --- audit ---
    def append_audit(self, record: AuditRecord) -> None:
        self.audit.append(record)

    def audit_for_restore(self) -> List[AuditRecord]:
        """Applied records, newest first — the restore order."""
        return [r for r in reversed(self.audit) if r.applied]


class DynamoState(InMemoryState):
    """Same interface, persisted to one DynamoDB table (PK=kind, SK=key).

    Read-through on init, write-through on mutation. Uses only PutItem and
    Query: clearing a value writes an empty one rather than deleting an item.
    """

    def __init__(self, table_name: str, client, load: bool = True) -> None:  # client: boto3 dynamodb
        super().__init__()
        self._table = table_name
        self._client = client
        if load:
            self.load()

    def load(self) -> None:
        """Restore everything so a cold start keeps its memory."""
        for kind, target in (("baseline", self._baselines), ("trip", self._last_trip)):
            for key, value in self._query(kind):
                target[key] = float(value)
        for key, value in self._query("streak"):
            self._streaks[key] = int(value)
        for _, value in self._query("latch"):
            self._latch = json.loads(value) if value else None
        for _, value in self._query("status"):
            self._status = json.loads(value) if value else None

    def load_audit(self) -> List[AuditRecord]:
        records = [AuditRecord(**json.loads(value)) for _, value in self._query("audit") if value]
        self.audit = sorted(records, key=lambda r: r.timestamp)
        return list(self.audit)

    def _query(self, kind: str):
        kwargs = {"TableName": self._table, "KeyConditionExpression": "pk = :k",
                  "ExpressionAttributeValues": {":k": {"S": kind}}}
        while True:
            resp = self._client.query(**kwargs)
            for item in resp.get("Items", []):
                yield item["sk"]["S"], item["value"]["S"]
            if "LastEvaluatedKey" not in resp:
                return
            kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]

    def update_baseline(self, service: str, usd_per_hour: float, alpha: float = 0.05) -> None:
        super().update_baseline(service, usd_per_hour, alpha)
        self._put("baseline", service, str(self._baselines[service]))

    def bump_streak(self, service: str) -> int:
        n = super().bump_streak(service)
        self._put("streak", service, str(n))
        return n

    def reset_streak(self, service: str) -> None:
        if self._streaks.get(service, 0) == 0:
            return  # skip a write per service per tick in the common case
        super().reset_streak(service)
        self._put("streak", service, "0")

    def record_trip(self, reason: str, now: Optional[float] = None) -> None:
        super().record_trip(reason, now)
        self._put("trip", reason, str(self._last_trip[reason]))

    def set_latch(self, reason: str, level: int, since: float, last_action: float,
                  widened: bool = False) -> None:
        super().set_latch(reason, level, since, last_action, widened)
        self._put("latch", "current", json.dumps(self._latch))

    def clear_latch(self) -> None:
        super().clear_latch()
        self._put("latch", "current", "")

    def put_status(self, status: Dict[str, object]) -> None:
        super().put_status(status)
        self._put("status", "current", json.dumps(status))

    def append_audit(self, record: AuditRecord) -> None:
        super().append_audit(record)
        self._put("audit", f"{record.timestamp}:{record.resource_id}", json.dumps(record.__dict__))

    def _put(self, kind: str, key: str, value: str) -> None:
        self._client.put_item(
            TableName=self._table,
            Item={"pk": {"S": kind}, "sk": {"S": key}, "value": {"S": value}},
        )
