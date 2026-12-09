"""Usage collectors — a shelf of same-shaped modules.

Each collector exposes `collect(clients, window_start, window_end) -> List[UsageSample]`.
To add a service: copy one file, change the metric math, register it below.
(Good first issue territory.)
"""
from typing import Callable, Dict, List, Optional

from ..events import UsageSample
from . import ec2, lambda_ as lambda_collector, nat

Collector = Callable[[Dict[str, object], float, float], List[UsageSample]]

REGISTRY: Dict[str, Collector] = {
    "lambda": lambda_collector.collect,
    "ec2": ec2.collect,
    "nat": nat.collect,
}


def collect_all(clients: Dict[str, object], window_start: float, window_end: float,
                enabled=None, errors: Optional[List[str]] = None) -> List[UsageSample]:
    """Run every collector. With `errors` given, a failing collector is recorded
    there and the rest still run (one AccessDenied must not blind the fuse);
    without it, failures raise."""
    samples: List[UsageSample] = []
    for name, fn in REGISTRY.items():
        if enabled is not None and name not in enabled:
            continue
        try:
            samples.extend(fn(clients, window_start, window_end))
        except Exception as exc:
            if errors is None:
                raise
            errors.append(f"collector {name} failed: {type(exc).__name__}: {exc}")
    return samples
