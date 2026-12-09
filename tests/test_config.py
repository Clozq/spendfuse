import pytest

from spendfuse.config import ConfigError, load_config, parse_acceleration, parse_config
from spendfuse.events import Level

BASE = {"budget": {"monthly_cap": 100, "hourly_velocity_cap": 5}}


def test_defaults_are_safe():
    cfg = parse_config(BASE)
    assert cfg.response.mode == "dry-run"
    assert cfg.response.dry_run is True
    assert cfg.response.break_glass is False
    assert cfg.response.ladder == [Level.ALERT, Level.THROTTLE, Level.STOP]
    assert cfg.protected_tags == ["spendfuse:protected"]
    assert cfg.budget.acceleration.factor == 4.0 and cfg.budget.acceleration.minutes == 15


@pytest.mark.parametrize("raw,msg", [
    ({}, "missing required"),
    ({"budget": {"monthly_cap": 100}}, "missing required"),
    ({**BASE, "surprise": 1}, "unknown key"),
    ({"budget": {"monthly_cap": 100, "hourly_velocity_cap": 5, "typo_cap": 1}}, "unknown key"),
    ({"budget": {"monthly_cap": -1, "hourly_velocity_cap": 5}}, "positive"),
    ({**BASE, "response": {"mode": "yolo"}}, "dry-run"),
    ({**BASE, "response": {"ladder": ["alert", "nuke"]}}, "unknown ladder level"),
    ({**BASE, "response": {"ladder": ["stop"]}}, "must include 'alert'"),
    ({**BASE, "response": {"ladder": ["alert", "break_glass"]}}, "break_glass is false"),
    ({**BASE, "notify": {"pagerduty": "x"}}, "unknown key"),
])
def test_invalid_configs_fail_loudly(raw, msg):
    with pytest.raises(ConfigError, match=msg):
        parse_config(raw)


@pytest.mark.parametrize("raw", ["4x", "x/15m", "1x/15m", "4x/0m", "fast"])
def test_bad_acceleration(raw):
    with pytest.raises(ConfigError):
        parse_acceleration(raw)


def test_acceleration_parses_decimals():
    a = parse_acceleration("2.5x/10m")
    assert a.factor == 2.5 and a.minutes == 10


def test_env_expansion(monkeypatch):
    monkeypatch.setenv("HOOK", "https://hooks.slack.test/abc")
    cfg = parse_config({**BASE, "notify": {"slack_webhook": "${HOOK}"}})
    assert cfg.notify.slack_webhook == "https://hooks.slack.test/abc"


def test_example_file_is_valid():
    import os
    path = os.path.join(os.path.dirname(__file__), "..", "examples", "spendfuse.yml")
    cfg = load_config(path)
    assert cfg.response.dry_run
