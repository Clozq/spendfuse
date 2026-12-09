"""Offline runaway simulator. No AWS account, no cost, no credentials.

Replays a synthetic Lambda invoke-loop: a quiet baseline, then a runaway that
compounds every 5-minute window. Runs the real engine in dry-run against fake
clients, and reports how many minutes after the runaway began the fuse tripped.
This is the source of the README demo and the benchmark's SpendFuse column.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Dict, List, Optional

from .config import Config, parse_config
from .engine import FuseEngine, TickResult
from .events import UsageSample
from .pricemap import LAMBDA_PER_GB_SECOND
from .responder import SafeCaller
from .state import InMemoryState
from .velocity import WINDOW_MINUTES

WINDOW_S = WINDOW_MINUTES * 60

DEMO_CONFIG = {
    "budget": {"monthly_cap": 200, "hourly_velocity_cap": 5, "acceleration": "4x/15m"},
    "response": {"mode": "dry-run", "ladder": ["alert", "throttle", "stop"]},
}


class _FakeTagClient:
    """Pretends an account has 3 stoppable Lambdas and 1 protected one."""

    def get_resources(self, **_: object) -> Dict[str, object]:
        def fn(name: str, protected: bool = False) -> Dict[str, object]:
            tags = [{"Key": "spendfuse:stoppable", "Value": "true"}]
            if protected:
                tags.append({"Key": "spendfuse:protected", "Value": "true"})
            return {"ResourceARN": f"arn:aws:lambda:us-east-1:123456789012:function:{name}",
                    "Tags": tags}
        return {"ResourceTagMappingList": [
            fn("image-resizer"), fn("webhook-retry-loop"), fn("nightly-etl"),
            fn("payments-api", protected=True),
        ]}


@dataclass
class SimResult:
    detected_minute: Optional[int]
    runaway_rate_at_detection: Optional[float]
    tick: Optional[TickResult]
    timeline: List[Dict[str, float]]
    status: Dict[str, object]


def _lambda_sample(usd_per_hour: float, start: float, name: str) -> UsageSample:
    gb_seconds = usd_per_hour * (WINDOW_S / 3600.0) / LAMBDA_PER_GB_SECOND
    return UsageSample(service="lambda", resource_id=name, units=gb_seconds,
                       unit_type="gb_seconds", window_start=start, window_end=start + WINDOW_S)


def run(config: Optional[Config] = None, baseline_usd_per_hour: float = 0.40,
        warmup_windows: int = 24, growth_per_window: float = 1.6,
        max_runaway_windows: int = 36, t0: float = 1_765_000_000.0) -> SimResult:
    config = config or parse_config(DEMO_CONFIG)
    if not config.response.dry_run:
        raise ValueError("the simulator only runs in dry-run mode")
    state = InMemoryState()
    caller = SafeCaller({"tag": _FakeTagClient()}, dry_run=True)
    engine = FuseEngine(config, state, caller)
    timeline: List[Dict[str, float]] = []

    t = t0
    for _ in range(warmup_windows):
        engine.tick([_lambda_sample(baseline_usd_per_hour, t, "image-resizer")], now=t + WINDOW_S)
        t += WINDOW_S

    rate = baseline_usd_per_hour
    for i in range(1, max_runaway_windows + 1):
        rate *= growth_per_window
        samples = [_lambda_sample(baseline_usd_per_hour, t, "image-resizer"),
                   _lambda_sample(rate, t, "webhook-retry-loop")]
        result = engine.tick(samples, now=t + WINDOW_S)
        minute = i * WINDOW_MINUTES
        timeline.append({"minute": minute, "usd_per_hour": result.usd_per_hour})
        if result.trip is not None:
            return SimResult(minute, result.usd_per_hour, result, timeline, engine.last_status)
        t += WINDOW_S
    return SimResult(None, None, None, timeline, engine.last_status)


def render(sim: SimResult) -> str:
    from .notify import format_trip

    lines = ["SpendFuse runaway simulator (offline, dry-run, synthetic data)", ""]
    for point in sim.timeline:
        bar = "#" * min(int(point["usd_per_hour"] * 4), 60)
        lines.append(f"  t+{int(point['minute']):>3}m  ${point['usd_per_hour']:>8.2f}/hr  {bar}")
    lines.append("")
    if sim.tick is None or sim.tick.trip is None:
        lines.append("Fuse did not trip within the simulated window.")
        return "\n".join(lines)
    lines.append(f"Fuse tripped {sim.detected_minute} minutes after the runaway began "
                 f"(simulated; reason: {sim.tick.trip.reason}).")
    lines.append("")
    lines.append(format_trip(sim.tick.trip, sim.tick.planned, dry_run=True))
    return "\n".join(lines)


def write_status(sim: SimResult, path: str) -> None:
    """Export the final snapshot stamped with the real current time (the
    simulation's own clock is synthetic) and labeled as simulated, so the MCP
    server's staleness guard treats it as fresh for demos."""
    import time

    snapshot = dict(sim.status, updated_at=time.time(), simulated=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(snapshot, fh, indent=2)
