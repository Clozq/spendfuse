import pytest

from spendfuse.config import parse_config
from spendfuse.events import Level, RateEstimate, UsageSample
from spendfuse.pricemap import EC2_HOURLY, EC2_UNKNOWN_HOURLY, estimate_sample_usd, sample_usd_per_hour
from spendfuse.state import InMemoryState
from spendfuse.velocity import VelocityEngine

CFG = parse_config({"budget": {"monthly_cap": 100, "hourly_velocity_cap": 10,
                               "acceleration": "4x/15m"}})


def ec2(itype, hours=1.0):
    return UsageSample("ec2", "i-1", hours, "instance_hours", 0, hours * 3600,
                       {"instance_type": itype})


def test_price_map_known_and_unknown_types():
    assert estimate_sample_usd(ec2("p4d.24xlarge")) == pytest.approx(EC2_HOURLY["p4d.24xlarge"])
    assert estimate_sample_usd(ec2("mystery.huge")) == pytest.approx(EC2_UNKNOWN_HOURLY)


def test_rate_is_independent_of_window_length():
    five_min = UsageSample("ec2", "i-1", 5 / 60, "instance_hours", 0, 300,
                           {"instance_type": "m5.large"})
    assert sample_usd_per_hour(five_min) == pytest.approx(EC2_HOURLY["m5.large"])


def test_unmapped_unit_raises():
    with pytest.raises(KeyError):
        estimate_sample_usd(UsageSample("s3", "b", 1, "requests", 0, 300))


def test_estimates_aggregate_per_service_and_name_top_resource():
    eng = VelocityEngine(InMemoryState())
    samples = [ec2("m5.large"), ec2("p3.2xlarge"),
               UsageSample("ec2", "i-big", 1, "instance_hours", 0, 3600,
                           {"instance_type": "p4d.24xlarge"})]
    [est] = eng.estimate(samples)
    assert est.service == "ec2"
    assert est.usd_per_hour == pytest.approx(0.096 + 3.06 + 32.77, rel=1e-3)
    assert "i-big" in est.evidence


def test_velocity_cap_trips_immediately_even_cold():
    eng = VelocityEngine(InMemoryState())
    trip = eng.check([RateEstimate("ec2", 12.0, "x")], CFG.budget, Level.STOP)
    assert trip is not None and trip.reason == "velocity_cap" and trip.level == Level.STOP
    assert "estimate" in trip.detail


def test_cold_start_learns_baseline_without_tripping():
    state = InMemoryState()
    eng = VelocityEngine(state)
    assert eng.check([RateEstimate("lambda", 1.0, "x")], CFG.budget, Level.STOP) is None
    assert state.get_baseline("lambda") == 1.0


def test_acceleration_needs_sustained_windows():
    state = InMemoryState()
    eng = VelocityEngine(state)
    eng.check([RateEstimate("lambda", 1.0, "x")], CFG.budget, Level.STOP)  # baseline 1.0
    spike = [RateEstimate("lambda", 5.0, "x")]  # 5x baseline, under the $10 cap
    assert eng.check(spike, CFG.budget, Level.STOP) is None   # window 1
    assert eng.check(spike, CFG.budget, Level.STOP) is None   # window 2
    trip = eng.check(spike, CFG.budget, Level.STOP)           # window 3 = 15 min
    assert trip is not None and trip.reason == "acceleration"


def test_offenders_aggregate_all_samples_of_a_resource():
    eng = VelocityEngine(InMemoryState())
    lam = lambda rid, units, kind: UsageSample("lambda", rid, units, kind, 0, 3600)  # noqa: E731
    # "loop" has two samples (compute + invocations) that only win together
    [est] = eng.estimate([
        lam("loop", 60_000, "gb_seconds"), lam("loop", 5_000_000, "invocations"),
        lam("steady", 100_000, "gb_seconds"), lam("tiny", 1_000, "gb_seconds"),
    ])
    assert est.offenders[0] == "loop"           # $1.00 + $1.00 beats steady's $1.67
    assert "steady" in est.offenders and "tiny" not in est.offenders
    assert "top resource: loop" in est.evidence


@pytest.mark.parametrize("growth,max_minutes", [(1.3, 40), (1.15, 60), (1.08, 100)])
def test_slow_ramps_trip_on_acceleration_not_late_cap(growth, max_minutes):
    """Regression: an ungated baseline learned slow ramps and detection fell back
    to the absolute cap 35-65 minutes later."""
    from spendfuse import simulator
    sim = simulator.run(growth_per_window=growth, max_runaway_windows=120)
    assert sim.tick.trip.reason == "acceleration"
    assert sim.detected_minute <= max_minutes


def test_noisy_normal_traffic_never_trips():
    import random
    rng = random.Random(42)
    state = InMemoryState()
    eng = VelocityEngine(state)
    for _ in range(2000):  # ~1 week of 5-minute windows, +/-60% noise around $1/hr
        rate = 1.0 * rng.uniform(0.4, 1.6)
        assert eng.check([RateEstimate("lambda", rate, "x")], CFG.budget, Level.STOP) is None


def test_legitimate_step_up_is_absorbed_without_tripping():
    state = InMemoryState()
    eng = VelocityEngine(state)
    for _ in range(50):
        eng.check([RateEstimate("lambda", 1.0, "x")], CFG.budget, Level.STOP)
    for _ in range(500):  # traffic doubles and stays there (a launch, not a runaway)
        assert eng.check([RateEstimate("lambda", 2.0, "x")], CFG.budget, Level.STOP) is None
    assert state.get_baseline("lambda") > 1.5  # slowly learned the new normal


def test_acceleration_streak_resets_on_calm_window():
    state = InMemoryState()
    eng = VelocityEngine(state)
    eng.check([RateEstimate("lambda", 1.0, "x")], CFG.budget, Level.STOP)
    spike, calm = [RateEstimate("lambda", 5.0, "x")], [RateEstimate("lambda", 1.0, "x")]
    eng.check(spike, CFG.budget, Level.STOP)
    eng.check(spike, CFG.budget, Level.STOP)
    eng.check(calm, CFG.budget, Level.STOP)          # resets streak
    assert eng.check(spike, CFG.budget, Level.STOP) is None
    assert eng.check(spike, CFG.budget, Level.STOP) is None
