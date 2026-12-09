"""Deploy artifacts must agree with the code's safety model."""
import os

import yaml

from spendfuse.config import parse_config
from spendfuse.iam import build_policy

ROOT = os.path.join(os.path.dirname(__file__), "..")
CFN = os.path.join(ROOT, "deploy", "cloudformation", "spendfuse.yaml")


class _CfnLoader(yaml.SafeLoader):
    pass


def _any_tag(loader, suffix, node):
    if isinstance(node, yaml.ScalarNode):
        return {f"!{suffix}": loader.construct_scalar(node)}
    if isinstance(node, yaml.SequenceNode):
        return {f"!{suffix}": loader.construct_sequence(node)}
    return {f"!{suffix}": loader.construct_mapping(node)}


_CfnLoader.add_multi_constructor("!", _any_tag)


def load_cfn():
    with open(CFN) as fh:
        return yaml.load(fh, Loader=_CfnLoader)  # noqa: S506 - SafeLoader subclass


def test_cfn_policy_matches_generated_policy():
    cfn = load_cfn()
    stmts = cfn["Resources"]["FuseRole"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"]
    cfn_by_sid = {s["Sid"]: s for s in stmts}
    for gen in build_policy()["Statement"]:
        if gen["Sid"] == "StateAndNotify":
            continue  # CFN scopes these to its own resources
        assert sorted(cfn_by_sid[gen["Sid"]]["Action"]) == sorted(gen["Action"]), gen["Sid"]
        assert cfn_by_sid[gen["Sid"]]["Effect"] == gen["Effect"]
        assert cfn_by_sid[gen["Sid"]].get("Condition") == gen.get("Condition")


def test_cfn_defaults_to_dry_run():
    assert load_cfn()["Parameters"]["Mode"]["Default"] == "dry-run"


def test_cfn_inline_config_renders_to_valid_config():
    cfn = load_cfn()
    env = cfn["Resources"]["FuseFunction"]["Properties"]["Environment"]["Variables"]
    template = env["SPENDFUSE_CONFIG_INLINE"]["!Sub"]
    rendered = (template.replace("${MonthlyCap}", "200").replace("${HourlyVelocityCap}", "5")
                .replace("${Mode}", "dry-run")
                .replace("${AlertTopic}", "arn:aws:sns:us-east-1:1:t")
                .replace("${!SLACK_WEBHOOK}", "${SLACK_WEBHOOK}"))
    cfg = parse_config(yaml.safe_load(rendered))
    assert cfg.response.dry_run and cfg.budget.monthly_cap == 200


def test_dead_mans_switch_alarms_in_both_deploys():
    res = load_cfn()["Resources"]
    silent = res["FuseSilentAlarm"]["Properties"]
    assert silent["MetricName"] == "Invocations" and silent["TreatMissingData"] == "breaching"
    assert res["FuseErrorsAlarm"]["Properties"]["MetricName"] == "Errors"
    assert "spendfuse_degraded" in res["DegradedMetricFilter"]["Properties"]["FilterPattern"]
    with open(os.path.join(ROOT, "deploy", "terraform", "main.tf")) as fh:
        tf = fh.read()
    for needle in ('metric_name         = "Invocations"', 'treat_missing_data  = "breaching"',
                   'metric_name         = "Errors"', "spendfuse_degraded"):
        assert needle in tf, needle


def test_agent_reader_policy_is_query_only():
    stmt = load_cfn()["Resources"]["AgentStatusReaderPolicy"]["Properties"]["PolicyDocument"]["Statement"]
    assert [s["Action"] for s in stmt] == ["dynamodb:Query"]
    with open(os.path.join(ROOT, "deploy", "terraform", "main.tf")) as fh:
        tf = fh.read()
    reader = tf.split('resource "aws_iam_policy" "agent_status_reader"')[1].split("resource ")[0]
    assert '"dynamodb:Query"' in reader and "PutItem" not in reader


def test_degraded_log_line_matches_metric_filter():
    """The handler's log line must be what the metric filter looks for."""
    import inspect
    from spendfuse import handler
    assert '"spendfuse_degraded"' in inspect.getsource(handler)


def test_lambda_never_runs_concurrently():
    cfn = load_cfn()
    assert cfn["Resources"]["FuseFunction"]["Properties"]["ReservedConcurrentExecutions"] == 1
    with open(os.path.join(ROOT, "deploy", "terraform", "main.tf")) as fh:
        assert "reserved_concurrent_executions = 1" in fh.read()
