"""The fast signal: usage samples -> estimated $/hr -> velocity & acceleration trips.

This is the differentiator. Billing data lags hours; usage metrics lag minutes.
Every output is labeled an estimate.

Baseline learning is anomaly-gated: windows running well above baseline are not
learned at full speed, otherwise a slow runaway ramp teaches the baseline that
the ramp is "normal" and acceleration detection goes blind.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional

from .config import BudgetConfig
from .events import Level, RateEstimate, Trip, UsageSample
from .pricemap import sample_usd_per_hour
from .state import InMemoryState

WINDOW_MINUTES = 5  # collectors report in 5-minute windows

OFFENDER_SHARE = 0.20      # a resource is an offender if it drives >= 20% of its service's rate
LEARN_ALPHA = 0.05         # normal learning speed (calm windows)
SLOW_LEARN_ALPHA = 0.005   # elevated-but-not-alarming windows: learn 10x slower
ELEVATED_FACTOR = 1.5      # above this multiple of baseline, a window counts as elevated


class VelocityEngine:
    def __init__(self, state: InMemoryState) -> None:
        self._state = state

    def estimate(self, samples: List[UsageSample]) -> List[RateEstimate]:
        """Aggregate samples into one estimated $/hr rate per service, naming offenders."""
        per_resource: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for s in samples:
            per_resource[s.service][s.resource_id] += sample_usd_per_hour(s)

        estimates = []
        for svc, resources in per_resource.items():
            total = sum(resources.values())
            ranked = sorted(resources.items(), key=lambda kv: -kv[1])
            offenders = tuple(rid for rid, rate in ranked
                              if total > 0 and rate / total >= OFFENDER_SHARE)
            top_id, top_rate = ranked[0]
            estimates.append(RateEstimate(
                service=svc,
                usd_per_hour=round(total, 4),
                evidence=f"top resource: {top_id} (~${top_rate:.2f}/hr of ${total:.2f}/hr estimated)",
                offenders=offenders,
            ))
        return sorted(estimates, key=lambda e: -e.usd_per_hour)

    def check(
        self, estimates: List[RateEstimate], budget: BudgetConfig, max_level: Level
    ) -> Optional[Trip]:
        """Velocity cap first (absolute), then acceleration (relative to baseline)."""
        total = sum(e.usd_per_hour for e in estimates)

        if total >= budget.hourly_velocity_cap:
            return Trip(
                level=max_level,
                reason="velocity_cap",
                detail=(
                    f"estimated spend rate ${total:.2f}/hr >= cap "
                    f"${budget.hourly_velocity_cap:.2f}/hr (estimate from usage metrics)"
                ),
                estimates=estimates,
            )

        accel = budget.acceleration
        windows_needed = max(accel.minutes // WINDOW_MINUTES, 1)
        for est in estimates:
            baseline = self._state.get_baseline(est.service)
            if baseline is None or baseline <= 0:
                # cold start: no baseline yet -> velocity cap only; start learning
                self._state.update_baseline(est.service, est.usd_per_hour, alpha=1.0)
                continue
            ratio = est.usd_per_hour / baseline
            if ratio >= accel.factor:
                # anomalous: never learn from it
                streak = self._state.bump_streak(est.service)
                if streak >= windows_needed:
                    self._state.reset_streak(est.service)
                    return Trip(
                        level=max_level,
                        reason="acceleration",
                        detail=(
                            f"{est.service} at ${est.usd_per_hour:.2f}/hr is "
                            f"{ratio:.1f}x its baseline (${baseline:.2f}/hr), "
                            f"sustained {accel.minutes}m (estimate from usage metrics)"
                        ),
                        estimates=estimates,
                    )
                continue
            self._state.reset_streak(est.service)
            alpha = SLOW_LEARN_ALPHA if ratio >= ELEVATED_FACTOR else LEARN_ALPHA
            self._state.update_baseline(est.service, est.usd_per_hour, alpha=alpha)
        return None
