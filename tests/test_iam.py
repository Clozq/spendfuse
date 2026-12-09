import json
import os

from spendfuse.iam import build_policy, policy_json

POLICY_PATH = os.path.join(os.path.dirname(__file__), "..", "deploy", "iam-policy.json")


def all_actions(policy, effect="Allow"):
    return {a for s in policy["Statement"] if s["Effect"] == effect for a in s["Action"]}


def test_checked_in_policy_matches_code():
    with open(POLICY_PATH) as fh:
        assert fh.read() == policy_json(), "run: spendfuse iam-policy > deploy/iam-policy.json"


def test_policy_grants_nothing_destructive():
    for action in all_actions(build_policy(break_glass=True)):
        verb = action.split(":", 1)[1].lower()
        for bad in ("terminate", "delete", "purge", "destroy", "remove"):
            if bad in verb:
                assert action == "lambda:DeleteFunctionConcurrency", action


def test_mutations_scoped_to_tags_and_protected_denied():
    p = build_policy()
    by_sid = {s["Sid"]: s for s in p["Statement"]}
    act = by_sid["ActOnlyOnStoppableTagged"]
    assert "ec2:StopInstances" in act["Action"]
    assert "aws:ResourceTag/spendfuse:stoppable" in json.dumps(act["Condition"])
    deny = by_sid["NeverTouchProtected"]
    assert deny["Effect"] == "Deny" and set(deny["Action"]) == set(act["Action"])


def test_break_glass_permission_only_when_opted_in():
    assert "iam:UpdateAccessKey" not in all_actions(build_policy())
    assert "iam:UpdateAccessKey" in all_actions(build_policy(break_glass=True))
