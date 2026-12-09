"""Generate the least-privilege IAM policy from the responder's frozen call list.

Single source of truth: responder.ALLOWED_CALLS. A test asserts the checked-in
deploy/iam-policy.json equals this output, so policy and code cannot drift.

Defense in depth: mutating actions are allowed only on resources carrying the
stoppable tag, and explicitly DENIED on anything carrying the protected tag —
so even a SpendFuse bug cannot touch a protected resource.
"""
from __future__ import annotations

import json
from typing import Dict, List

from .responder import ALLOWED_CALLS, MUTATING_CALLS

_IAM_SERVICE = {"tag": "tag", "lambda": "lambda", "ec2": "ec2",
                "autoscaling": "autoscaling", "iam": "iam"}

# Read-only calls made outside the responder (collectors, evaluator, notifier, state).
COLLECTOR_READS = sorted([
    "cloudwatch:GetMetricData",
    "lambda:ListFunctions",
    "ec2:DescribeInstances",
    "ec2:DescribeNatGateways",
    "ce:GetCostAndUsage",
])


def _to_action(call: str) -> str:
    service, method = call.split(".", 1)
    return f"{_IAM_SERVICE[service]}:" + "".join(p.capitalize() for p in method.split("_"))


def build_policy(stoppable_tag: str = "spendfuse:stoppable",
                 protected_tag: str = "spendfuse:protected",
                 break_glass: bool = False) -> Dict[str, object]:
    reads = sorted({_to_action(c) for c in ALLOWED_CALLS - MUTATING_CALLS} | set(COLLECTOR_READS))
    tagged = sorted(_to_action(c) for c in MUTATING_CALLS if not c.startswith("iam."))
    statements: List[Dict[str, object]] = [
        {"Sid": "ReadOnlyObservation", "Effect": "Allow", "Action": reads, "Resource": "*"},
        {"Sid": "ActOnlyOnStoppableTagged", "Effect": "Allow", "Action": tagged, "Resource": "*",
         "Condition": {"StringLike": {f"aws:ResourceTag/{stoppable_tag}": "*"}}},
        {"Sid": "NeverTouchProtected", "Effect": "Deny", "Action": tagged, "Resource": "*",
         "Condition": {"Null": {f"aws:ResourceTag/{protected_tag}": "false"}}},
        {"Sid": "StateAndNotify", "Effect": "Allow",
         "Action": ["dynamodb:PutItem", "dynamodb:Query", "sns:Publish"],
         "Resource": "*"},
    ]
    if break_glass:
        statements.append({"Sid": "BreakGlassDeactivateKeys", "Effect": "Allow",
                           "Action": ["iam:UpdateAccessKey"], "Resource": "*"})
    return {"Version": "2012-10-17", "Statement": statements}


def policy_json(**kwargs) -> str:
    return json.dumps(build_policy(**kwargs), indent=2) + "\n"
