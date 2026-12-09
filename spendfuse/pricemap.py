"""Static price map: usage units -> estimated USD. Regenerated weekly in CI
from the AWS Price List API (see scripts/update_pricemap.py in a later stage).

Every number here is an on-demand us-east-1 estimate. SpendFuse always labels
its output as an estimate; the authoritative number is Cost Explorer's.
"""
from __future__ import annotations

from .events import UsageSample

# USD per instance-hour, on-demand, us-east-1 (representative subset; the CI
# job expands this).
EC2_HOURLY = {
    "t3.micro": 0.0104,
    "t3.medium": 0.0416,
    "m5.large": 0.096,
    "m5.4xlarge": 0.768,
    "c5.9xlarge": 1.53,
    "g5.xlarge": 1.006,
    "p3.2xlarge": 3.06,
    "p4d.24xlarge": 32.77,
}
EC2_UNKNOWN_HOURLY = 0.50  # conservative default for unmapped types

LAMBDA_PER_GB_SECOND = 0.0000166667
LAMBDA_PER_MILLION_INVOCATIONS = 0.20
NAT_PER_GB = 0.045
EBS_GP3_PER_GB_MONTH = 0.08

_HOURS_PER_MONTH = 730.0


def estimate_sample_usd(sample: UsageSample) -> float:
    """Estimated USD represented by one usage sample (for its window)."""
    if sample.service == "ec2" and sample.unit_type == "instance_hours":
        itype = sample.meta.get("instance_type", "")
        return sample.units * EC2_HOURLY.get(itype, EC2_UNKNOWN_HOURLY)
    if sample.service == "lambda" and sample.unit_type == "gb_seconds":
        return sample.units * LAMBDA_PER_GB_SECOND
    if sample.service == "lambda" and sample.unit_type == "invocations":
        return sample.units / 1_000_000 * LAMBDA_PER_MILLION_INVOCATIONS
    if sample.service == "nat" and sample.unit_type == "gb":
        return sample.units * NAT_PER_GB
    if sample.service == "ebs" and sample.unit_type == "gb_provisioned":
        # storage is billed monthly; convert the window share to USD
        hours = max((sample.window_end - sample.window_start) / 3600.0, 0.0)
        return sample.units * EBS_GP3_PER_GB_MONTH * hours / _HOURS_PER_MONTH
    raise KeyError(f"no price mapping for {sample.service}/{sample.unit_type}")


def sample_usd_per_hour(sample: UsageSample) -> float:
    """Estimated spend *rate* implied by one sample."""
    window_hours = (sample.window_end - sample.window_start) / 3600.0
    if window_hours <= 0:
        return 0.0
    return estimate_sample_usd(sample) / window_hours
