"""Lambda: duration x memory -> GB-seconds, plus invocation count."""
from __future__ import annotations

from typing import Dict, List

from ..events import UsageSample
from ._cw import metric_sum


def collect(clients: Dict[str, object], window_start: float, window_end: float) -> List[UsageSample]:
    lam, cw = clients["lambda"], clients["cloudwatch"]
    samples: List[UsageSample] = []
    for page in lam.get_paginator("list_functions").paginate():  # type: ignore[attr-defined]
        for fn in page.get("Functions", []):
            name, mem_mb = fn["FunctionName"], fn.get("MemorySize", 128)
            dims = [{"Name": "FunctionName", "Value": name}]
            duration_ms = metric_sum(cw, "AWS/Lambda", "Duration", dims, window_start, window_end)
            invocations = metric_sum(cw, "AWS/Lambda", "Invocations", dims, window_start, window_end)
            if duration_ms:
                samples.append(UsageSample(
                    service="lambda", resource_id=name,
                    units=duration_ms / 1000.0 * mem_mb / 1024.0, unit_type="gb_seconds",
                    window_start=window_start, window_end=window_end,
                ))
            if invocations:
                samples.append(UsageSample(
                    service="lambda", resource_id=name, units=invocations,
                    unit_type="invocations", window_start=window_start, window_end=window_end,
                ))
    return samples
