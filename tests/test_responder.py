"""The safety model. If any test here fails, do not ship."""
import pytest

from spendfuse import responder as R
from spendfuse.config import parse_config
from spendfuse.events import Level, Trip
from spendfuse.state import InMemoryState

from .fakes import ASG_ARN, EC2_ARN, LAMBDA_ARN, PROTECT, STOP, Recorder, tag_mapping


def cfg(mode="enforce", ladder=("alert", "throttle", "stop"), **resp):
    return parse_config({"budget": {"monthly_cap": 100, "hourly_velocity_cap": 5},
                         "response": {"mode": mode, "ladder": list(ladder), **resp}})


def account():
    """A fake account: 2 stoppable lambdas, 1 protected lambda, 1 stoppable EC2,
    1 protected EC2, 1 stoppable ASG."""
    tag = Recorder({"get_resources": tag_mapping(
        (LAMBDA_ARN.format("loop-fn"), STOP),
        (LAMBDA_ARN.format("etl-fn"), STOP),
        (LAMBDA_ARN.format("payments"), PROTECT),
        (EC2_ARN.format("i-gpu"), STOP),
        (EC2_ARN.format("i-db"), PROTECT),
        (ASG_ARN.format("workers"), STOP),
    )})
    lam = Recorder({"get_function_concurrency": {}})
    ec2 = Recorder()
    asg = Recorder({"describe_auto_scaling_groups": {
        "AutoScalingGroups": [{"MinSize": 2, "DesiredCapacity": 5}]}})
    iam = Recorder()
    return {"tag": tag, "lambda": lam, "ec2": ec2, "autoscaling": asg, "iam": iam}


def trip(level=Level.STOP):
    return Trip(level=level, reason="velocity_cap", detail="test")


def mutating_names(clients):
    return [(svc, name) for svc, c in clients.items() for name, _ in c.calls
            if f"{svc}.{name}" in R.MUTATING_CALLS]


# ---- invariant 1 & 2: frozen allow-list, no destructive verbs ----

def test_allowed_calls_contain_no_destructive_verbs_except_reviewed():
    for call in R.ALLOWED_CALLS:
        method = call.split(".", 1)[1]
        if any(v in method for v in R.DESTRUCTIVE_VERBS):
            assert call in R.REVIEWED_EXCEPTIONS, f"unreviewed destructive call: {call}"


def test_reviewed_exceptions_are_minimal():
    assert R.REVIEWED_EXCEPTIONS == {"lambda.delete_function_concurrency"}


@pytest.mark.parametrize("call", [
    "ec2.terminate_instances", "s3.delete_bucket", "rds.delete_db_instance",
    "lambda.delete_function", "dynamodb.delete_table", "iam.delete_access_key",
])
def test_safe_caller_refuses_destructive_calls(call):
    caller = R.SafeCaller({}, dry_run=False)
    with pytest.raises(R.SafetyViolation):
        caller.call(call)


def test_safe_caller_refuses_unlisted_calls():
    with pytest.raises(R.SafetyViolation, match="allow-list"):
        R.SafeCaller({}, dry_run=False).call("ec2.modify_instance_attribute")


def test_no_module_bypasses_safe_caller():
    """Static check: only SafeCaller may getattr() into AWS clients."""
    import inspect
    src = inspect.getsource(R)
    assert src.count("getattr(self._clients") == 1


# ---- invariant 3: dry-run never mutates ----

def test_dry_run_makes_zero_mutating_calls_but_plans_everything():
    clients = account()
    state = InMemoryState()
    planned = R.Responder(R.SafeCaller(clients, dry_run=True), cfg(mode="dry-run"), state).respond(trip())
    assert mutating_names(clients) == []
    assert {p.resource_id for p in planned} == {"loop-fn", "etl-fn", "i-gpu", "workers"}
    assert all(not rec.applied for rec in state.audit)


def test_safe_caller_blocks_mutation_in_dry_run_even_if_asked():
    with pytest.raises(R.SafetyViolation, match="dry-run"):
        R.SafeCaller(account(), dry_run=True).call("ec2.stop_instances", InstanceIds=["i-gpu"])


# ---- invariant 4: protected resources are never touched ----

def test_protected_resources_never_planned_or_touched():
    clients = account()
    planned = R.Responder(R.SafeCaller(clients, dry_run=False), cfg(), InMemoryState()).respond(trip())
    touched = {p.resource_id for p in planned}
    assert "payments" not in touched and "i-db" not in touched
    for _, kwargs in clients["lambda"].calls + clients["ec2"].calls:
        assert "payments" not in str(kwargs) and "i-db" not in str(kwargs)


def test_guard_two_catches_protected_target_that_slipped_through():
    sneaky = R.Target(EC2_ARN.format("i-db"), "ec2", "i-db", dict(PROTECT))
    with pytest.raises(R.SafetyViolation, match="protected"):
        R.StopEc2().apply(R.SafeCaller(account(), dry_run=False), sneaky, cfg())


def test_guard_two_refuses_untagged_target():
    untagged = R.Target(EC2_ARN.format("i-x"), "ec2", "i-x", {})
    with pytest.raises(R.SafetyViolation, match="untagged"):
        R.StopEc2().apply(R.SafeCaller(account(), dry_run=False), untagged, cfg())


def test_protected_tag_with_value_match():
    assert R.is_protected({"env": "prod"}, ["env=prod"])
    assert not R.is_protected({"env": "dev"}, ["env=prod"])


# ---- ladder ordering ----

def test_ladder_respects_trip_level():
    clients = account()
    planned = R.Responder(R.SafeCaller(clients, dry_run=False), cfg(), InMemoryState()).respond(
        trip(level=Level.THROTTLE))
    actions = {p.action for p in planned}
    assert actions == {"throttle_lambda", "scale_asg_to_zero"}
    assert clients["ec2"].calls == []


def test_alert_only_ladder_takes_no_action():
    clients = account()
    planned = R.Responder(R.SafeCaller(clients, dry_run=False), cfg(ladder=("alert",)),
                          InMemoryState()).respond(trip(level=Level.ALERT))
    assert planned == [] and clients["tag"].calls == []


def test_stop_uses_stop_never_terminate():
    clients = account()
    R.Responder(R.SafeCaller(clients, dry_run=False), cfg(), InMemoryState()).respond(trip())
    assert ("stop_instances", {"InstanceIds": ["i-gpu"]}) in clients["ec2"].calls
    assert not any("terminate" in name for name, _ in clients["ec2"].calls)


# ---- break-glass: opt-in only ----

def test_break_glass_requires_opt_in_and_key_list():
    c = cfg(ladder=("alert", "break_glass"), break_glass=True, break_glass_keys=[])
    assert R.DeactivateKeys().plan([], c) == []
    with pytest.raises(R.SafetyViolation):
        R.DeactivateKeys().apply_key(R.SafeCaller(account(), dry_run=False), "AKIAX", c)


def test_break_glass_only_touches_listed_keys():
    clients = account()
    c = cfg(ladder=("alert", "throttle", "stop", "break_glass"), break_glass=True,
            break_glass_keys=["AKIAAGENT"])
    R.Responder(R.SafeCaller(clients, dry_run=False), c, InMemoryState()).respond(
        trip(level=Level.BREAK_GLASS))
    assert clients["iam"].calls == [("update_access_key",
                                     {"AccessKeyId": "AKIAAGENT", "Status": "Inactive"})]


# ---- invariant 5: restore round-trip ----

def test_restore_reverts_everything_newest_first():
    clients = account()
    state = InMemoryState()
    caller = R.SafeCaller(clients, dry_run=False)
    R.Responder(caller, cfg(), state).respond(trip())
    for c in clients.values():
        c.calls.clear()

    n = R.restore(caller, state.audit)
    assert n == 4
    assert ("start_instances", {"InstanceIds": ["i-gpu"]}) in clients["ec2"].calls
    assert ("update_auto_scaling_group",
            {"AutoScalingGroupName": "workers", "MinSize": 2, "DesiredCapacity": 5}) \
        in clients["autoscaling"].calls
    # functions had no reserved concurrency before -> remove the setting we added
    assert ("delete_function_concurrency", {"FunctionName": "loop-fn"}) in clients["lambda"].calls


def test_restore_puts_back_prior_reserved_concurrency():
    clients = account()
    clients["lambda"] = Recorder({"get_function_concurrency": {"ReservedConcurrentExecutions": 7}})
    state = InMemoryState()
    caller = R.SafeCaller(clients, dry_run=False)
    R.Responder(caller, cfg(ladder=("alert", "throttle")), state).respond(trip(Level.THROTTLE))
    clients["lambda"].calls.clear()
    R.restore(caller, state.audit)
    assert ("put_function_concurrency",
            {"FunctionName": "loop-fn", "ReservedConcurrentExecutions": 7}) in clients["lambda"].calls


def test_restore_skips_dry_run_records_and_reports_failures():
    state = InMemoryState()
    R.Responder(R.SafeCaller(account(), dry_run=True), cfg(mode="dry-run"), state).respond(trip())
    assert R.restore(R.SafeCaller(account(), dry_run=False), state.audit) == 0

    failures = []
    bad = R.SafeCaller({}, dry_run=False)  # no clients -> every revert fails
    enforce_state = InMemoryState()
    R.Responder(R.SafeCaller(account(), dry_run=False), cfg(), enforce_state).respond(trip())
    R.restore(bad, enforce_state.audit, on_error=lambda rec, exc: failures.append(rec))
    assert len(failures) == 4
