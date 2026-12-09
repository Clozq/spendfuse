"""Load and validate spendfuse.yml. Unknown keys fail loudly; dry-run is the default."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import yaml

from .events import LEVEL_NAMES, Level

_ACCEL_RE = re.compile(r"^(\d+(?:\.\d+)?)x/(\d+)m$")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Acceleration:
    factor: float    # e.g. 4.0  -> rate must be >= 4x baseline
    minutes: int     # sustained for this many minutes


@dataclass(frozen=True)
class BudgetConfig:
    monthly_cap: float
    hourly_velocity_cap: float
    acceleration: Acceleration


@dataclass(frozen=True)
class ResponseConfig:
    mode: str                      # "dry-run" | "enforce"
    ladder: List[Level]
    break_glass: bool
    break_glass_keys: List[str]    # explicit IAM access key ids; empty = refuse
    targeting: str = "offenders"   # "offenders": act on the runaway resources first | "all"
    escalate_after_minutes: int = 10  # wait this long after an action before climbing a level

    @property
    def dry_run(self) -> bool:
        return self.mode != "enforce"

    @property
    def max_level(self) -> Level:
        return max(self.ladder)

    @property
    def first_level(self) -> Level:
        """Where a fresh trip starts: the lowest acting rung, or alert if none."""
        acting = [lvl for lvl in self.ladder if lvl > Level.ALERT]
        return min(acting) if acting else Level.ALERT

    def next_level(self, current: int) -> Optional[Level]:
        higher = [lvl for lvl in self.ladder if lvl > current]
        return min(higher) if higher else None


@dataclass(frozen=True)
class NotifyConfig:
    slack_webhook: Optional[str] = None
    sns_topic: Optional[str] = None


@dataclass(frozen=True)
class Config:
    budget: BudgetConfig
    response: ResponseConfig
    notify: NotifyConfig
    protected_tags: List[str] = field(default_factory=lambda: ["spendfuse:protected"])
    stoppable_tag: str = "spendfuse:stoppable"
    cooldown_minutes: int = 30


def _expand_env(value: Any) -> Any:
    if isinstance(value, str):
        return os.path.expandvars(value)
    return value


def _require_keys(section: Dict[str, Any], allowed: Dict[str, bool], where: str) -> None:
    """allowed maps key -> required?"""
    unknown = set(section) - set(allowed)
    if unknown:
        raise ConfigError(f"unknown key(s) in {where}: {sorted(unknown)}")
    missing = [k for k, req in allowed.items() if req and k not in section]
    if missing:
        raise ConfigError(f"missing required key(s) in {where}: {missing}")


def parse_acceleration(raw: str) -> Acceleration:
    m = _ACCEL_RE.match(str(raw).strip())
    if not m:
        raise ConfigError(f"acceleration must look like '4x/15m', got {raw!r}")
    factor, minutes = float(m.group(1)), int(m.group(2))
    if factor <= 1 or minutes < 1:
        raise ConfigError("acceleration factor must be > 1 and window >= 1 minute")
    return Acceleration(factor=factor, minutes=minutes)


def load_config(path: str) -> Config:
    with open(path, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return parse_config(raw if raw is not None else {})


def parse_config(raw: Dict[str, Any]) -> Config:
    if not isinstance(raw, dict):
        raise ConfigError("config root must be a mapping")
    _require_keys(
        raw,
        {"budget": True, "response": False, "notify": False,
         "protected_tags": False, "stoppable_tag": False, "cooldown_minutes": False},
        "config root",
    )

    b = raw["budget"]
    _require_keys(
        b, {"monthly_cap": True, "hourly_velocity_cap": True, "acceleration": False}, "budget"
    )
    budget = BudgetConfig(
        monthly_cap=float(b["monthly_cap"]),
        hourly_velocity_cap=float(b["hourly_velocity_cap"]),
        acceleration=parse_acceleration(b.get("acceleration", "4x/15m")),
    )
    if budget.monthly_cap <= 0 or budget.hourly_velocity_cap <= 0:
        raise ConfigError("caps must be positive")

    r = raw.get("response", {})
    _require_keys(
        r, {"mode": False, "ladder": False, "break_glass": False, "break_glass_keys": False,
            "targeting": False, "escalate_after_minutes": False},
        "response",
    )
    targeting = r.get("targeting", "offenders")
    if targeting not in ("offenders", "all"):
        raise ConfigError(f"response.targeting must be 'offenders' or 'all', got {targeting!r}")
    escalate_after = int(r.get("escalate_after_minutes", 10))
    if escalate_after < 1:
        raise ConfigError("response.escalate_after_minutes must be >= 1")
    mode = r.get("mode", "dry-run")
    if mode not in ("dry-run", "enforce"):
        raise ConfigError(f"response.mode must be 'dry-run' or 'enforce', got {mode!r}")
    ladder_raw = r.get("ladder", ["alert", "throttle", "stop"])
    try:
        ladder = [LEVEL_NAMES[name] for name in ladder_raw]
    except KeyError as exc:
        raise ConfigError(f"unknown ladder level {exc.args[0]!r}") from exc
    if Level.ALERT not in ladder:
        raise ConfigError("ladder must include 'alert'")
    break_glass = bool(r.get("break_glass", False))
    keys = list(r.get("break_glass_keys", []))
    if Level.BREAK_GLASS in ladder and not break_glass:
        raise ConfigError("ladder includes break_glass but response.break_glass is false")
    response = ResponseConfig(
        mode=mode, ladder=sorted(set(ladder)), break_glass=break_glass, break_glass_keys=keys,
        targeting=targeting, escalate_after_minutes=escalate_after,
    )

    n = raw.get("notify", {})
    _require_keys(n, {"slack_webhook": False, "sns_topic": False}, "notify")
    notify = NotifyConfig(
        slack_webhook=_expand_env(n.get("slack_webhook")),
        sns_topic=_expand_env(n.get("sns_topic")),
    )

    return Config(
        budget=budget,
        response=response,
        notify=notify,
        protected_tags=list(raw.get("protected_tags", ["spendfuse:protected"])),
        stoppable_tag=str(raw.get("stoppable_tag", "spendfuse:stoppable")),
        cooldown_minutes=int(raw.get("cooldown_minutes", 30)),
    )
