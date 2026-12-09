"""AWS Lambda entry point. EventBridge invokes this every 5 minutes.

Environment:
  SPENDFUSE_CONFIG          path to spendfuse.yml bundled with the function
  SPENDFUSE_CONFIG_INLINE   YAML config text (overrides SPENDFUSE_CONFIG)
  SPENDFUSE_TABLE           DynamoDB table name for state
  SPENDFUSE_CE_POLL_HOURS   how often to poll Cost Explorer (default 6).
                            Cost Explorer's API is billed per request (~$0.01);
                            polling every tick would cost ~$86/month. The fast
                            velocity check runs every tick and costs ~nothing.
"""
from __future__ import annotations

import json
import os
import time

from .collectors import collect_all
from .config import load_config, parse_config
from .engine import FuseEngine
from .evaluator import SlowEvaluator
from .responder import SafeCaller
from .state import DynamoState
from .velocity import WINDOW_MINUTES

_RUNTIME = None  # reused across warm invocations


def _load_config():
    """SPENDFUSE_CONFIG_INLINE (YAML text, used by the CloudFormation quick-launch)
    wins over SPENDFUSE_CONFIG (path to a bundled file)."""
    inline = os.environ.get("SPENDFUSE_CONFIG_INLINE")
    if inline:
        import yaml

        return parse_config(yaml.safe_load(inline))
    return load_config(os.environ.get("SPENDFUSE_CONFIG", "spendfuse.yml"))


def _build():
    import boto3  # type: ignore[import-not-found]

    config = _load_config()
    clients = {
        "tag": boto3.client("resourcegroupstaggingapi"),
        "lambda": boto3.client("lambda"),
        "ec2": boto3.client("ec2"),
        "autoscaling": boto3.client("autoscaling"),
        "iam": boto3.client("iam"),
        "cloudwatch": boto3.client("cloudwatch"),
    }
    state = DynamoState(os.environ["SPENDFUSE_TABLE"], boto3.client("dynamodb"))
    caller = SafeCaller(clients, dry_run=config.response.dry_run)
    engine = FuseEngine(config, state, caller, sns_client=boto3.client("sns"))
    slow = SlowEvaluator(boto3.client("ce", region_name="us-east-1"), state)
    return engine, slow, clients


def lambda_handler(event, context):  # noqa: ARG001 - Lambda signature
    global _RUNTIME
    if _RUNTIME is None:
        _RUNTIME = _build()
    engine, slow, clients = _RUNTIME
    end = time.time()
    errors: list = []
    samples = collect_all(clients, end - WINDOW_MINUTES * 60, end, errors=errors)
    result = engine.tick(samples, now=end, degraded=errors)

    poll_minutes = int(float(os.environ.get("SPENDFUSE_CE_POLL_HOURS", "6")) * 60)
    if not engine.state.in_cooldown("ce_poll", poll_minutes, now=end):
        engine.state.record_trip("ce_poll", now=end)
        try:
            slow_trip = slow.check(engine.config, now=end)
        except Exception as exc:  # Cost Explorer outage must not stop the fast path
            result.degraded.append(f"cost explorer failed: {type(exc).__name__}: {exc}")
            slow_trip = None
        if slow_trip is not None and result.trip is None:
            engine.fire_external(slow_trip, result, now=end)

    if result.degraded:
        # Surfaced in logs + status; the CloudWatch alarm on this metric pages a human.
        print(json.dumps({"spendfuse_degraded": result.degraded}))

    return {
        "usd_per_hour_estimate": result.usd_per_hour,
        "tripped": engine.last_status.get("tripped", False),
        "reason": result.trip.reason if result.trip else None,
        "level": result.trip.level.name.lower() if result.trip else None,
        "escalated": result.escalated,
        "planned": [p.description for p in result.planned],
        "degraded": result.degraded,
        "mode": engine.config.response.mode,
    }
