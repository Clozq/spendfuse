"""FuseEngine: one tick = samples -> estimates -> trip? -> respond -> notify -> status.

The fuse is LATCHED: once tripped it stays tripped (and the MCP server keeps
denying new spend) until a human runs `spendfuse rearm`. While latched:
  - if spend is still over the line after `escalate_after_minutes`, climb ONE
    rung of the ladder, widened from the offenders to everything tagged;
  - at the top rung, re-alert "still burning" at most every `cooldown_minutes`.
A fresh trip starts at the lowest acting rung — graduated, never binary — except
an emergency (rate >= 3x the velocity cap, or the monthly cap itself), which goes
straight to the configured maximum.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .config import Config
from .events import Level, PlannedChange, RateEstimate, Trip, UsageSample
from .notify import notify_all
from .responder import Responder, SafeCaller
from .state import InMemoryState
from .velocity import VelocityEngine

EMERGENCY_FACTOR = 3.0


@dataclass
class TickResult:
    estimates: List[RateEstimate]
    trip: Optional[Trip] = None
    planned: List[PlannedChange] = field(default_factory=list)
    notified: List[str] = field(default_factory=list)
    suppressed_by_cooldown: bool = False   # over the line, but held by the latch timers
    escalated: bool = False
    scope: str = "none"
    degraded: List[str] = field(default_factory=list)

    @property
    def usd_per_hour(self) -> float:
        return round(sum(e.usd_per_hour for e in self.estimates), 4)


class FuseEngine:
    def __init__(self, config: Config, state: InMemoryState, caller: SafeCaller,
                 sns_client=None, opener=None) -> None:
        self.config = config
        self.state = state
        self.caller = caller
        self._velocity = VelocityEngine(state)
        self._responder = Responder(caller, config, state)
        self._sns = sns_client
        self._opener = opener
        self.last_status: Dict[str, object] = {}

    def tick(self, samples: List[UsageSample], now: Optional[float] = None,
             month_to_date: Optional[float] = None,
             degraded: Optional[List[str]] = None) -> TickResult:
        now = time.time() if now is None else now
        estimates = self._velocity.estimate(samples)
        result = TickResult(estimates=estimates, degraded=list(degraded or []))
        trip = self._velocity.check(estimates, self.config.budget, self.config.response.max_level)
        if trip is not None:
            trip.created_at = now
            self._handle(trip, now, result)
        self._publish_status(result, now, month_to_date)
        return result

    def fire_external(self, trip: Trip, result: TickResult, now: Optional[float] = None,
                      month_to_date: Optional[float] = None) -> None:
        """Handle a trip raised elsewhere (the slow Cost Explorer check)."""
        now = time.time() if now is None else now
        trip.created_at = now
        self._handle(trip, now, result)
        self._publish_status(result, now, month_to_date)

    # ------------------------------------------------------------- internals

    def _is_emergency(self, trip: Trip) -> bool:
        if trip.reason == "monthly_cap":
            return True  # the hard cap is the hard cap
        total = sum(e.usd_per_hour for e in trip.estimates)
        return trip.reason == "velocity_cap" and \
            total >= self.config.budget.hourly_velocity_cap * EMERGENCY_FACTOR

    def _handle(self, trip: Trip, now: float, result: TickResult) -> None:
        resp = self.config.response
        latch = self.state.get_latch()
        emergency = self._is_emergency(trip)

        if latch is None:
            target = resp.max_level if emergency else resp.first_level
            widen, since, exclude = False, now, set()
            self.state.set_latch(trip.reason, target, since=now, last_action=now)
        else:
            current = int(latch["level"])  # type: ignore[arg-type]
            since = float(latch["since"])  # type: ignore[arg-type]
            if now - float(latch["last_action"]) < resp.escalate_after_minutes * 60:  # type: ignore[arg-type]
                result.suppressed_by_cooldown = True
                return
            nxt = resp.max_level if emergency else resp.next_level(current)
            if nxt is not None and nxt > current:
                target = nxt
                trip.detail = (f"ESCALATING to {Level(target).name.lower()} — "
                               f"spend continued: {trip.detail}")
            elif not latch.get("widened"):
                # at the top, but so far only the offenders were hit: widen once
                target = current
                trip.detail = f"WIDENING to all tagged resources — spend continued: {trip.detail}"
            else:
                self._still_burning(trip, now, current, result)
                return
            widen = True
            exclude = self.state.acted_on_since(since)  # never act twice in one incident
            result.escalated = True
            self.state.set_latch(str(latch["reason"]), target, since=since,
                                 last_action=now, widened=True)

        levels = [lvl for lvl in resp.ladder if lvl <= target]
        trip.level = Level(target)
        result.trip = trip
        result.planned = self._responder.respond(trip, levels=levels, widen=widen,
                                                 exclude=exclude)
        result.scope = self._responder.last_scope
        self._notify(trip, result)

    def _still_burning(self, trip: Trip, now: float, level: int, result: TickResult) -> None:
        if self.state.in_cooldown("still_burning", self.config.cooldown_minutes, now=now):
            result.suppressed_by_cooldown = True
            return
        self.state.record_trip("still_burning", now=now)
        trip.level = Level(level)
        trip.detail = f"STILL BURNING at the top of the ladder — human action needed: {trip.detail}"
        result.trip = trip
        self._notify(trip, result)

    def _notify(self, trip: Trip, result: TickResult) -> None:
        result.notified = notify_all(
            self.config.notify, trip, result.planned, self.config.response.dry_run,
            sns_client=self._sns, opener=self._opener, errors=result.degraded,
        )

    def _publish_status(self, result: TickResult, now: float,
                        month_to_date: Optional[float]) -> None:
        status = self.status_snapshot(result, now, month_to_date)
        self.last_status = status
        try:
            self.state.put_status(status)
        except Exception as exc:  # status is best-effort; the fuse must keep working
            result.degraded.append(f"status write failed: {type(exc).__name__}: {exc}")
            status["degraded"] = list(result.degraded)

    def status_snapshot(self, result: TickResult, now: float,
                        month_to_date: Optional[float]) -> Dict[str, object]:
        """What the MCP server and dashboards read. Plain JSON-able dict."""
        latch = self.state.get_latch()
        return {
            "updated_at": now,
            "usd_per_hour_estimate": result.usd_per_hour,
            "hourly_velocity_cap": self.config.budget.hourly_velocity_cap,
            "monthly_cap": self.config.budget.monthly_cap,
            "month_to_date": month_to_date,
            "tripped": latch is not None,
            "trip_reason": latch["reason"] if latch else None,
            "trip_level": Level(int(latch["level"])).name.lower() if latch else None,  # type: ignore[arg-type]
            "tripped_since": latch["since"] if latch else None,
            "mode": self.config.response.mode,
            "services": {e.service: e.usd_per_hour for e in result.estimates},
            "degraded": list(result.degraded),
        }


def rearm(state: InMemoryState) -> Optional[Dict[str, object]]:
    """Clear the latch. Returns what was cleared (None if the fuse wasn't tripped).
    Does NOT undo actions — run `spendfuse restore` for that."""
    latch = state.get_latch()
    state.clear_latch()
    if latch:
        status = state.get_status()
        if status:
            status.update(tripped=False, trip_reason=None, trip_level=None, tripped_since=None)
            state.put_status(status)
    return latch
