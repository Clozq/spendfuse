"""NAT gateway: bytes processed -> GB (a classic silent bill-burner)."""
from __future__ import annotations

from typing import Dict, List

from ..events import UsageSample
from ._cw import metric_sum


def collect(clients: Dict[str, object], window_start: float, window_end: float) -> List[UsageSample]:
    ec2, cw = clients["ec2"], clients["cloudwatch"]
    samples: List[UsageSample] = []
    resp = ec2.describe_nat_gateways(  # type: ignore[attr-defined]
        Filter=[{"Name": "state", "Values": ["available"]}]
    )
    for gw in resp.get("NatGateways", []):
        gw_id = gw["NatGatewayId"]
        dims = [{"Name": "NatGatewayId", "Value": gw_id}]
        total_bytes = (
            metric_sum(cw, "AWS/NATGateway", "BytesOutToDestination", dims, window_start, window_end)
            + metric_sum(cw, "AWS/NATGateway", "BytesInFromDestination", dims, window_start, window_end)
        )
        if total_bytes:
            samples.append(UsageSample(
                service="nat", resource_id=gw_id, units=total_bytes / 1e9, unit_type="gb",
                window_start=window_start, window_end=window_end,
            ))
    return samples
