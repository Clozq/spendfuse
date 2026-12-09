"""Typed events shared across the engine. No AWS imports here."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Dict, List, Optional, Tuple


class Level(IntEnum):
    """Response ladder levels. Order matters: a trip at level N runs levels 1..N."""

    ALERT = 1
    THROTTLE = 2
    STOP = 3
    BREAK_GLASS = 4


LEVEL_NAMES = {
    "alert": Level.ALERT,
    "throttle": Level.THROTTLE,
    "stop": Level.STOP,
    "break_glass": Level.BREAK_GLASS,
}


@dataclass(frozen=True)
class UsageSample:
    """One usage observation from a collector (near-real-time signal)."""

    service: str          # e.g. "lambda", "ec2", "nat", "ebs"
    resource_id: str      # function name, instance id, ...
    units: float          # unit count in the window
    unit_type: str        # "gb_seconds", "instance_hours", "gb", ...
    window_start: float   # epoch seconds
    window_end: float
    meta: Dict[str, str] = field(default_factory=dict)  # e.g. {"instance_type": "p4d.24xlarge"}


@dataclass(frozen=True)
class RateEstimate:
    """Estimated spend rate for one service. Always an estimate; say so."""

    service: str
    usd_per_hour: float
    evidence: str  # human-readable: which resources, which metric
    offenders: Tuple[str, ...] = ()  # resource ids driving most of this rate, biggest first


@dataclass
class Trip:
    """The fuse tripped. Carries everything a responder and a human need."""

    level: Level
    reason: str                         # "velocity_cap" | "acceleration" | "monthly_cap"
    detail: str                         # human-readable explanation
    estimates: List[RateEstimate] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    data_freshness: Optional[float] = None  # epoch of newest underlying datapoint


@dataclass(frozen=True)
class PlannedChange:
    """What an action would do. Powers dry-run and the audit trail."""

    action: str        # action name, e.g. "throttle_lambda"
    api_call: str      # exact client call, e.g. "lambda.put_function_concurrency"
    resource_id: str
    description: str


@dataclass(frozen=True)
class AuditRecord:
    """One applied (or dry-run) change. Everything needed to revert."""

    action: str
    api_call: str
    resource_id: str
    prior_state: Dict[str, str]   # whatever revert() needs
    applied: bool                 # False in dry-run
    timestamp: float = 0.0
