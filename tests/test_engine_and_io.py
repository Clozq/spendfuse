"""Engine wiring, slow evaluator, notifications, collectors, simulator, CLI."""
import datetime as dt

import pytest

from spendfuse import cli, simulator
from spendfuse.collectors import collect_all
from spendfuse.config import parse_config
from spendfuse.engine import FuseEngine
from spendfuse.evaluator import SlowEvaluator
from spendfuse.events import Level, PlannedChange, RateEstimate, Trip, UsageSample
from spendfuse.notify import format_trip, notify_all
from spendfuse.pricemap import LAMBDA_PER_GB_SECOND
from spendfuse.responder import SafeCaller
from spendfuse.state import InMemoryState

from .fakes import FakePaginator, LAMBDA_ARN, STOP, Recorder, tag_mapping

CFG = parse_config({"budget": {"monthly_cap": 100, "hourly_velocity_cap": 5},
                    "notify": {"slack_webhook": "https://hooks.slack.test/x"},
                    "cooldown_minutes": 30})


class FakeResp:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def capture_opener(sent):
    def opener(req, timeout):
        sent.append(req)
        return FakeResp()
    return opener


def lambda_sample(usd_per_hour, start=0.0):
    units = usd_per_hour * (300 / 3600) / LAMBDA_PER_GB_SECOND
    return UsageSample("lambda", "loop-fn", units, "gb_seconds", start, start + 300)


# ---- engine ----

def lifecycle_engine(sent, **response):
    from .fakes import EC2_ARN
    tag = Recorder({"get_resources": tag_mapping(
        (LAMBDA_ARN.format("loop-fn"), STOP), (LAMBDA_ARN.format("calm-fn"), STOP),
        (EC2_ARN.format("i-gpu"), STOP))})
    cfg = parse_config({"budget": {"monthly_cap": 100, "hourly_velocity_cap": 5},
                        "response": {"mode": "dry-run", "ladder": ["alert", "throttle", "stop"],
                                     **response},
                        "notify": {"slack_webhook": "https://hooks.slack.test/x"},
                        "cooldown_minutes": 30})
    return FuseEngine(cfg, InMemoryState(), SafeCaller({"tag": tag}, dry_run=True),
                      opener=capture_opener(sent))


def test_incident_lifecycle_graduated_latched_escalating():
    from spendfuse.engine import rearm
    sent = []
    engine = lifecycle_engine(sent)
    burn = [lambda_sample(9.0)]  # $9/hr vs $5 cap: over, but not an emergency (<3x)

    # t=0: fresh trip starts at the FIRST acting rung, on the offender only
    r = engine.tick(burn, now=0)
    assert r.trip.level == Level.THROTTLE and not r.escalated
    assert [p.resource_id for p in r.planned] == ["loop-fn"] and r.scope == "offenders"
    assert engine.last_status["tripped"] and engine.last_status["trip_level"] == "throttle"

    # t=5m: still burning, but give the throttle time to work
    r = engine.tick(burn, now=300)
    assert r.trip is None and r.suppressed_by_cooldown and len(sent) == 1

    # t=10m: still burning -> climb ONE rung, widened to everything tagged,
    # never touching loop-fn twice
    r = engine.tick(burn, now=600)
    assert r.escalated and r.trip.level == Level.STOP and r.scope == "all tagged"
    assert {(p.action, p.resource_id) for p in r.planned} == {
        ("throttle_lambda", "calm-fn"), ("stop_ec2", "i-gpu")}
    assert "ESCALATING" in r.trip.detail and len(sent) == 2

    # t=20m: top of ladder -> "still burning" alert, no new actions
    r = engine.tick(burn, now=1200)
    assert r.trip is not None and r.planned == [] and "STILL BURNING" in r.trip.detail
    r = engine.tick(burn, now=1500)  # within cooldown: quiet
    assert r.trip is None and len(sent) == 3

    # spend drops to normal: the fuse STAYS latched until a human re-arms
    r = engine.tick([lambda_sample(0.5)], now=3000)
    assert r.trip is None and engine.last_status["tripped"] is True

    cleared = rearm(engine.state)
    assert cleared["reason"] == "velocity_cap" and cleared["level"] == Level.STOP
    assert engine.state.get_status()["tripped"] is False
    r = engine.tick(burn, now=4000)  # a new incident starts at the bottom again
    assert r.trip.level == Level.THROTTLE and not r.escalated


def test_emergency_goes_straight_to_max_then_widens_once():
    engine = lifecycle_engine([])
    burn = [lambda_sample(20.0)]  # 4x the cap
    r = engine.tick(burn, now=0)
    assert r.trip.level == Level.STOP  # straight to the top...
    assert [p.resource_id for p in r.planned] == ["loop-fn"]  # ...but precise first
    r = engine.tick(burn, now=600)  # still burning: widen at the top rung
    assert "WIDENING" in r.trip.detail
    assert {p.resource_id for p in r.planned} == {"calm-fn", "i-gpu"}
    r = engine.tick(burn, now=1200)  # nothing left to do: alert only
    assert "STILL BURNING" in r.trip.detail and r.planned == []


def test_escalation_never_double_applies_so_restore_is_exact():
    """Regression: re-throttling a throttled function would record 0 as its
    prior concurrency, and restore would put back the throttle."""
    from spendfuse.responder import restore
    from .fakes import EC2_ARN
    tag = Recorder({"get_resources": tag_mapping(
        (LAMBDA_ARN.format("loop-fn"), STOP), (EC2_ARN.format("i-gpu"), STOP))})
    clients = {"tag": tag, "lambda": Recorder({"get_function_concurrency":
                                               {"ReservedConcurrentExecutions": 7}}),
               "ec2": Recorder()}
    cfg = parse_config({"budget": {"monthly_cap": 100, "hourly_velocity_cap": 5},
                        "response": {"mode": "enforce"}})
    caller = SafeCaller(clients, dry_run=False)
    engine = FuseEngine(cfg, InMemoryState(), caller)
    for minute in (0, 10, 20, 30):
        engine.tick([lambda_sample(9.0)], now=minute * 60)
    loop_records = [r for r in engine.state.audit if r.resource_id == "loop-fn"]
    assert len(loop_records) == 1 and loop_records[0].prior_state == {"reserved": "7"}

    clients["lambda"].calls.clear()
    restore(caller, engine.state.audit)
    assert ("put_function_concurrency", {"FunctionName": "loop-fn",
                                         "ReservedConcurrentExecutions": 7}) in clients["lambda"].calls


def test_targeting_all_acts_on_every_tagged_resource():
    engine = lifecycle_engine([], targeting="all")
    r = engine.tick([lambda_sample(9.0)], now=0)
    assert {p.resource_id for p in r.planned} == {"loop-fn", "calm-fn"}


def test_untagged_offender_falls_back_to_all_tagged():
    engine = lifecycle_engine([])
    sample = UsageSample("lambda", "untagged-fn", lambda_sample(9.0).units, "gb_seconds", 0, 300)
    r = engine.tick([sample], now=0)
    assert {p.resource_id for p in r.planned} == {"loop-fn", "calm-fn"}
    assert "no tagged offender" in r.scope


def test_notify_failure_is_isolated_and_reported():
    def broken_opener(req, timeout):
        raise OSError("slack is down")
    engine = lifecycle_engine([])
    engine._opener = broken_opener
    r = engine.tick([lambda_sample(9.0)], now=0)
    assert r.trip is not None and r.planned  # the fuse still acted
    assert r.notified == [] and "slack notify failed" in r.degraded[0]
    assert engine.last_status["degraded"] == r.degraded


def test_collector_failure_is_isolated():
    from spendfuse.collectors import collect_all
    errors = []
    lam = Recorder()
    lam.get_paginator = lambda _: (_ for _ in ()).throw(PermissionError("AccessDenied"))
    ec2 = Recorder({"describe_nat_gateways": {"NatGateways": []}})
    ec2.get_paginator = lambda _: FakePaginator([{"Reservations": [{"Instances": [
        {"InstanceId": "i-1", "InstanceType": "m5.large"}]}]}])
    samples = collect_all({"lambda": lam, "ec2": ec2, "cloudwatch": Recorder()}, 0, 300,
                          errors=errors)
    assert [s.resource_id for s in samples] == ["i-1"]  # ec2 still collected
    assert len(errors) == 1 and "collector lambda failed" in errors[0]
    with pytest.raises(PermissionError):
        collect_all({"lambda": lam, "ec2": ec2, "cloudwatch": Recorder()}, 0, 300)


def test_engine_status_snapshot_when_calm():
    engine = FuseEngine(CFG, InMemoryState(), SafeCaller({}, dry_run=True))
    engine.tick([lambda_sample(1.0)], now=50, month_to_date=12.5)
    s = engine.last_status
    assert s["tripped"] is False and s["month_to_date"] == 12.5
    assert s["usd_per_hour_estimate"] == pytest.approx(1.0, rel=1e-3)


# ---- slow evaluator ----

def ce_response(*amounts):
    return {"ResultsByTime": [{"Groups": [
        {"Keys": [svc], "Metrics": {"UnblendedCost": {"Amount": str(amt)}}}
        for svc, amt in amounts]}]}


def test_slow_evaluator_month_to_date_and_trip():
    ce = Recorder({"get_cost_and_usage": ce_response(("Amazon EC2", 80), ("AWS Lambda", 30))})
    ev = SlowEvaluator(ce, InMemoryState())
    trip = ev.check(CFG, today=dt.date(2026, 12, 10), now=0)
    assert trip is not None and trip.reason == "monthly_cap" and "lags" in trip.detail
    assert trip.estimates[0].service == "Amazon EC2"
    period = ce.calls[0][1]["TimePeriod"]
    assert period == {"Start": "2026-12-01", "End": "2026-12-10"}
    assert ev.check(CFG, today=dt.date(2026, 12, 10), now=60) is None  # cooldown


def test_slow_evaluator_under_cap():
    ce = Recorder({"get_cost_and_usage": ce_response(("Amazon EC2", 10))})
    assert SlowEvaluator(ce, InMemoryState()).check(CFG, today=dt.date(2026, 12, 10)) is None


# ---- notifications ----

def test_format_trip_labels_dry_run_and_estimates():
    trip = Trip(Level.THROTTLE, "acceleration", "lambda at 9x",
                [RateEstimate("lambda", 4.59, "top resource: loop-fn")])
    text = format_trip(trip, [PlannedChange("throttle_lambda", "x", "loop-fn", "set concurrency 0")],
                       dry_run=True)
    assert "DRY-RUN" in text and "estimates" in text and "loop-fn" in text


@pytest.mark.parametrize("url", ["file:///etc/passwd", "http://hooks.slack.test/x", "ftp://x"])
def test_slack_refuses_non_https(url):
    from spendfuse.notify import send_slack
    with pytest.raises(ValueError, match="https"):
        send_slack(url, "hi", opener=capture_opener([]))


def test_notify_all_sends_slack_payload():
    sent = []
    trip = Trip(Level.ALERT, "velocity_cap", "d")
    assert notify_all(CFG.notify, trip, [], True, opener=capture_opener(sent)) == ["slack"]
    assert b"SpendFuse tripped" in sent[0].data


# ---- collectors ----

def test_collectors_turn_metrics_into_samples():
    def metric_data(**kw):
        name = kw["MetricDataQueries"][0]["MetricStat"]["Metric"]["MetricName"]
        values = {"Duration": [600_000.0], "Invocations": [1000.0],
                  "BytesOutToDestination": [2e9], "BytesInFromDestination": [1e9]}[name]
        return {"MetricDataResults": [{"Values": values}]}

    lam = Recorder()
    lam.get_paginator = lambda _: FakePaginator([{"Functions": [
        {"FunctionName": "loop-fn", "MemorySize": 1024}]}])
    ec2 = Recorder({"describe_nat_gateways": {"NatGateways": [{"NatGatewayId": "nat-1"}]}})
    ec2.get_paginator = lambda _: FakePaginator([{"Reservations": [{"Instances": [
        {"InstanceId": "i-1", "InstanceType": "m5.large"}]}]}])
    clients = {"lambda": lam, "ec2": ec2, "cloudwatch": Recorder({"get_metric_data": metric_data})}

    samples = collect_all(clients, 0, 300)
    by = {(s.service, s.unit_type): s for s in samples}
    assert by[("lambda", "gb_seconds")].units == pytest.approx(600.0)   # 600s x 1GB
    assert by[("lambda", "invocations")].units == 1000
    assert by[("ec2", "instance_hours")].units == pytest.approx(300 / 3600)
    assert by[("nat", "gb")].units == pytest.approx(3.0)


# ---- simulator & CLI ----

def test_simulator_detects_runaway_within_30_minutes():
    sim = simulator.run()
    assert sim.detected_minute is not None and sim.detected_minute <= 30
    assert sim.tick.trip.reason in ("acceleration", "velocity_cap")
    planned = {p.resource_id for p in sim.tick.planned}
    assert "payments-api" not in planned and "webhook-retry-loop" in planned


def test_simulator_refuses_enforce_mode():
    enforce = parse_config({"budget": {"monthly_cap": 1, "hourly_velocity_cap": 1},
                            "response": {"mode": "enforce"}})
    with pytest.raises(ValueError):
        simulator.run(config=enforce)


def test_cli_validate_and_simulate(tmp_path, capsys):
    good = tmp_path / "ok.yml"
    good.write_text("budget:\n  monthly_cap: 50\n  hourly_velocity_cap: 2\n")
    assert cli.main(["validate", str(good)]) == 0
    assert "dry-run" in capsys.readouterr().out

    bad = tmp_path / "bad.yml"
    bad.write_text("budget:\n  monthly_cap: 50\n")
    assert cli.main(["validate", str(bad)]) == 1

    status_file = tmp_path / "status.json"
    assert cli.main(["simulate", "--status-out", str(status_file)]) == 0
    assert status_file.exists()
