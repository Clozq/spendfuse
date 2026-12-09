"""The slow signal: Cost Explorer month-to-date vs the monthly cap.

Authoritative but hours behind reality. Every reading is stamped with its
data-freshness time so alerts never overclaim.
"""
from __future__ import annotations

import datetime as dt
from typing import Dict, Optional, Tuple

from .config import Config
from .events import RateEstimate, Trip
from .state import InMemoryState


class SlowEvaluator:
    def __init__(self, ce_client, state: InMemoryState) -> None:
        """ce_client is duck-typed: anything with get_cost_and_usage(**kwargs)."""
        self._ce = ce_client
        self._state = state

    def month_to_date(self, today: Optional[dt.date] = None) -> Tuple[float, Dict[str, float]]:
        today = today or dt.date.today()
        start = today.replace(day=1)
        resp = self._ce.get_cost_and_usage(
            TimePeriod={"Start": start.isoformat(), "End": today.isoformat()},
            Granularity="DAILY",
            Metrics=["UnblendedCost"],
            GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
        )
        total = 0.0
        by_service: Dict[str, float] = {}
        for day in resp.get("ResultsByTime", []):
            for group in day.get("Groups", []):
                amount = float(group["Metrics"]["UnblendedCost"]["Amount"])
                svc = group["Keys"][0]
                by_service[svc] = by_service.get(svc, 0.0) + amount
                total += amount
        return total, by_service

    def check(self, config: Config, today: Optional[dt.date] = None,
              now: Optional[float] = None) -> Optional[Trip]:
        if self._state.in_cooldown("monthly_cap", config.cooldown_minutes, now=now):
            return None
        total, by_service = self.month_to_date(today)
        if total < config.budget.monthly_cap:
            return None
        self._state.record_trip("monthly_cap", now=now)
        top = sorted(by_service.items(), key=lambda kv: -kv[1])[:3]
        return Trip(
            level=config.response.max_level,
            reason="monthly_cap",
            detail=(
                f"month-to-date ${total:.2f} >= monthly cap "
                f"${config.budget.monthly_cap:.2f} (Cost Explorer; data lags hours)"
            ),
            estimates=[
                RateEstimate(service=svc, usd_per_hour=0.0, evidence=f"${amt:.2f} month-to-date")
                for svc, amt in top
            ],
        )
