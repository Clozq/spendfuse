"""Operator workflow against a deployed fuse (fake DynamoDB, fake AWS clients):
incident in enforce mode -> status -> MCP reads live status -> restore -> rearm."""
import json

import pytest

from spendfuse import cli
from spendfuse.config import parse_config
from spendfuse.engine import FuseEngine
from spendfuse.events import UsageSample
from spendfuse.mcp_server import dynamo_status_provider, decide
from spendfuse.pricemap import LAMBDA_PER_GB_SECOND
from spendfuse.responder import SafeCaller
from spendfuse.state import DynamoState

from .fakes import EC2_ARN, LAMBDA_ARN, STOP, Recorder, tag_mapping
from .test_state import FakeDynamo


def burn(usd_per_hour=9.0):
    units = usd_per_hour * (300 / 3600) / LAMBDA_PER_GB_SECOND
    return [UsageSample("lambda", "loop-fn", units, "gb_seconds", 0, 300)]


@pytest.fixture
def deployed(monkeypatch):
    """A fuse that tripped in enforce mode, persisted to a fake table."""
    db = FakeDynamo(page_size=3)
    aws = {
        "tag": Recorder({"get_resources": tag_mapping(
            (LAMBDA_ARN.format("loop-fn"), STOP), (EC2_ARN.format("i-gpu"), STOP))}),
        "lambda": Recorder({"get_function_concurrency": {"ReservedConcurrentExecutions": 7}}),
        "ec2": Recorder(), "autoscaling": Recorder(), "iam": Recorder(), "dynamodb": db,
    }
    cfg = parse_config({"budget": {"monthly_cap": 100, "hourly_velocity_cap": 5},
                        "response": {"mode": "enforce"}})
    engine = FuseEngine(cfg, DynamoState("fuse", db), SafeCaller(aws, dry_run=False))
    engine.tick(burn(), now=1000.0)
    engine.tick(burn(), now=1000.0 + 600)  # escalates: stops i-gpu
    monkeypatch.setattr(cli, "client_factory", lambda name: aws[name])
    return aws


def test_status_reads_the_table(deployed, capsys):
    assert cli.main(["status", "--table", "fuse"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["tripped"] and status["trip_level"] == "stop"


def test_mcp_reads_live_status_and_denies_while_tripped(deployed):
    status = dynamo_status_provider("fuse", deployed["dynamodb"])()
    verdict = decide(status, 0.10, now=status["updated_at"] + 60)
    assert verdict["decision"] == "deny" and "spendfuse rearm" in verdict["reasons"][0]


def test_mcp_fails_closed_when_table_unreachable():
    class Broken:
        def query(self, **_):
            raise ConnectionError("no route")
    assert dynamo_status_provider("fuse", Broken())() is None
    assert decide(None, 0.1)["decision"] == "deny"


def test_restore_preview_changes_nothing(deployed, capsys):
    deployed["lambda"].calls.clear()
    deployed["ec2"].calls.clear()
    assert cli.main(["restore", "--table", "fuse", "--preview"]) == 0
    out = capsys.readouterr().out
    assert "loop-fn" in out and "i-gpu" in out and "2 change(s)" in out
    assert deployed["lambda"].calls == [] and deployed["ec2"].calls == []


def test_restore_from_table_puts_everything_back(deployed, capsys):
    deployed["lambda"].calls.clear()
    assert cli.main(["restore", "--table", "fuse"]) == 0
    assert "restored 2" in capsys.readouterr().out
    assert ("start_instances", {"InstanceIds": ["i-gpu"]}) in deployed["ec2"].calls
    assert ("put_function_concurrency", {"FunctionName": "loop-fn",
                                         "ReservedConcurrentExecutions": 7}) in deployed["lambda"].calls


def test_rearm_clears_latch_in_table_and_mcp_allows_again(deployed, capsys):
    assert cli.main(["rearm", "--table", "fuse"]) == 0
    assert "re-armed" in capsys.readouterr().out
    fresh = DynamoState("fuse", deployed["dynamodb"])  # a cold-started Lambda sees it
    assert fresh.get_latch() is None
    status = dynamo_status_provider("fuse", deployed["dynamodb"])()
    assert status["tripped"] is False
    # re-armed, but the last reading was still $9/hr: new spend is denied on the
    # velocity rule, no longer on the latch
    v = decide(status, 0.10, now=status["updated_at"] + 60)
    assert v["decision"] == "deny" and "velocity cap" in v["reasons"][0]
    calm = dict(status, usd_per_hour_estimate=1.0)
    assert decide(calm, 0.10, now=status["updated_at"] + 60)["decision"] == "allow"


def test_rearm_and_status_on_status_file(tmp_path, capsys):
    f = tmp_path / "status.json"
    assert cli.main(["simulate", "--status-out", str(f)]) == 0
    assert json.loads(f.read_text())["tripped"] is True
    assert cli.main(["rearm", "--status-file", str(f)]) == 0
    assert json.loads(f.read_text())["tripped"] is False
    capsys.readouterr()
    assert cli.main(["status", "--status-file", str(f)]) == 0


def test_degraded_status_never_gives_a_clean_allow():
    status = {"updated_at": 100.0, "usd_per_hour_estimate": 0.5, "hourly_velocity_cap": 5,
              "monthly_cap": 200, "month_to_date": None, "tripped": False,
              "degraded": ["collector nat failed: AccessDenied"]}
    v = decide(status, 0.1, now=160.0)
    assert v["decision"] == "allow_with_warning" and "degraded" in v["reasons"][0]
