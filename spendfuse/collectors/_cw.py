"""Shared CloudWatch helper: one metric sum over a window."""
from __future__ import annotations

import datetime as dt
from typing import Dict, List


def metric_sum(cloudwatch, namespace: str, metric: str, dimensions: List[Dict[str, str]],
               window_start: float, window_end: float, stat: str = "Sum") -> float:
    period = max(int(window_end - window_start), 60)
    resp = cloudwatch.get_metric_data(
        MetricDataQueries=[{
            "Id": "m0",
            "MetricStat": {
                "Metric": {"Namespace": namespace, "MetricName": metric,
                           "Dimensions": dimensions},
                "Period": period,
                "Stat": stat,
            },
        }],
        StartTime=dt.datetime.fromtimestamp(window_start, tz=dt.timezone.utc),
        EndTime=dt.datetime.fromtimestamp(window_end, tz=dt.timezone.utc),
    )
    results = resp.get("MetricDataResults", [])
    if not results:
        return 0.0
    return float(sum(results[0].get("Values", [])))
