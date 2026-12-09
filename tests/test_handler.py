"""Lambda handler wiring with a fake runtime (no boto3 needed)."""
from spendfuse import handler
from spendfuse.config import parse_config
from spendfuse.engine import FuseEngine
from spendfuse.evaluator import SlowEvaluator
from spendfuse.responder import SafeCaller
from spendfuse.state import InMemoryState

from .fakes import FakePaginator, Recorder


def runtime(mtd_amount):
    cfg = parse_config({"budget": {"monthly_cap": 100, "hourly_velocity_cap": 50}})
    state = InMemoryState()
    ce = Recorder({"get_cost_and_usage": {"ResultsByTime": [{"Groups": [
        {"Keys": ["Amazon EC2"], "Metrics": {"UnblendedCost": {"Amount": str(mtd_amount)}}}]}]}})
    lam = Recorder()
    lam.get_paginator = lambda _: FakePaginator([{"Functions": []}])
    ec2 = Recorder({"describe_nat_gateways": {"NatGateways": []}})
    ec2.get_paginator = lambda _: FakePaginator([{"Reservations": []}])
    tag = Recorder({"get_resources": {"ResourceTagMappingList": []}})
    clients = {"lambda": lam, "ec2": ec2, "cloudwatch": Recorder(), "tag": tag}
    engine = FuseEngine(cfg, state, SafeCaller(clients, dry_run=True))
    return engine, SlowEvaluator(ce, state), clients, ce


def test_cost_explorer_polled_at_most_every_six_hours(monkeypatch):
    engine, slow, clients, ce = runtime(mtd_amount=10)
    monkeypatch.setattr(handler, "_RUNTIME", (engine, slow, clients))
    for _ in range(5):
        handler.lambda_handler({}, None)
    assert len(ce.calls) == 1  # 5 ticks, 1 paid API call


def test_inline_config_wins(monkeypatch):
    monkeypatch.setenv("SPENDFUSE_CONFIG_INLINE",
                       "budget: {monthly_cap: 42, hourly_velocity_cap: 3}\n"
                       "response: {mode: enforce}\n")
    monkeypatch.setenv("SPENDFUSE_CONFIG", "/nonexistent.yml")
    cfg = handler._load_config()
    assert cfg.budget.monthly_cap == 42 and cfg.response.mode == "enforce"


def test_slow_trip_fires_through_engine(monkeypatch):
    engine, slow, clients, ce = runtime(mtd_amount=150)  # over the $100 cap
    monkeypatch.setattr(handler, "_RUNTIME", (engine, slow, clients))
    out = handler.lambda_handler({}, None)
    assert out["tripped"] and out["reason"] == "monthly_cap" and out["mode"] == "dry-run"
    assert engine.last_status["tripped"] is True
