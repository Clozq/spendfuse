"""Notifications: Slack webhook (stdlib urllib) and SNS (injected client)."""
from __future__ import annotations

import json
import urllib.request
from typing import List, Optional

from .events import PlannedChange, Trip


def format_trip(trip: Trip, planned: List[PlannedChange], dry_run: bool) -> str:
    lines = [f"⚡ *SpendFuse tripped* — {trip.reason}", trip.detail, ""]
    for est in trip.estimates[:3]:
        lines.append(f"• {est.service}: ~${est.usd_per_hour:.2f}/hr — {est.evidence}")
    if planned:
        header = "*DRY-RUN — would do:*" if dry_run else "*Actions taken:*"
        lines.append("")
        lines.append(header)
        for p in planned:
            lines.append(f"• [{p.action}] {p.description}")
    lines.append("")
    lines.append("_All rates are estimates from usage metrics; billing data is authoritative._")
    return "\n".join(lines)


def send_slack(webhook_url: str, text: str, opener=urllib.request.urlopen) -> int:
    if not webhook_url.startswith("https://"):
        raise ValueError("slack_webhook must be an https:// URL")
    req = urllib.request.Request(  # noqa: S310 - scheme validated above
        webhook_url,
        data=json.dumps({"text": text}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with opener(req, timeout=10) as resp:  # noqa: S310 - scheme validated above
        return resp.status


def send_sns(sns_client, topic_arn: str, text: str) -> None:
    sns_client.publish(TopicArn=topic_arn, Subject="SpendFuse tripped", Message=text)


def notify_all(config_notify, trip: Trip, planned: List[PlannedChange],
               dry_run: bool, sns_client=None, opener=None,
               errors: Optional[List[str]] = None) -> List[str]:
    """Send to every configured channel; return the channels that succeeded.
    A failing channel never stops the others (or the fuse): with `errors` given,
    failures are recorded there; without it, the first failure raises after
    every channel has been tried."""
    text = format_trip(trip, planned, dry_run)
    sent: List[str] = []
    failures: List[str] = []
    if config_notify.slack_webhook:
        kwargs = {"opener": opener} if opener else {}
        try:
            send_slack(config_notify.slack_webhook, text, **kwargs)
            sent.append("slack")
        except Exception as exc:
            failures.append(f"slack notify failed: {type(exc).__name__}: {exc}")
    if config_notify.sns_topic and sns_client is not None:
        try:
            send_sns(sns_client, config_notify.sns_topic, text)
            sent.append("sns")
        except Exception as exc:
            failures.append(f"sns notify failed: {type(exc).__name__}: {exc}")
    if failures and errors is None:
        raise RuntimeError("; ".join(failures))
    if errors is not None:
        errors.extend(failures)
    return sent
