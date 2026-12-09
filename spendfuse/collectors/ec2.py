"""EC2: running instances x window length -> instance-hours by type."""
from __future__ import annotations

from typing import Dict, List

from ..events import UsageSample


def collect(clients: Dict[str, object], window_start: float, window_end: float) -> List[UsageSample]:
    ec2 = clients["ec2"]
    hours = (window_end - window_start) / 3600.0
    samples: List[UsageSample] = []
    paginator = ec2.get_paginator("describe_instances")  # type: ignore[attr-defined]
    pages = paginator.paginate(Filters=[{"Name": "instance-state-name", "Values": ["running"]}])
    for page in pages:
        for res in page.get("Reservations", []):
            for inst in res.get("Instances", []):
                samples.append(UsageSample(
                    service="ec2", resource_id=inst["InstanceId"], units=hours,
                    unit_type="instance_hours", window_start=window_start, window_end=window_end,
                    meta={"instance_type": inst.get("InstanceType", "")},
                ))
    return samples
