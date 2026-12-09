"""Hand-rolled fakes: record every call, return canned responses. No AWS needed."""
from __future__ import annotations

from typing import Dict, List, Tuple


class Recorder:
    def __init__(self, responses: Dict[str, object] = None) -> None:
        self.calls: List[Tuple[str, Dict]] = []
        self._responses = responses or {}

    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)

        def method(**kwargs):
            self.calls.append((name, kwargs))
            resp = self._responses.get(name, {})
            return resp(**kwargs) if callable(resp) else resp
        return method


class FakePaginator:
    def __init__(self, pages):
        self._pages = pages

    def paginate(self, **_):
        return iter(self._pages)


def tag_mapping(*resources):
    """resources: (arn, {tags})"""
    return {"ResourceTagMappingList": [
        {"ResourceARN": arn, "Tags": [{"Key": k, "Value": v} for k, v in tags.items()]}
        for arn, tags in resources
    ]}


LAMBDA_ARN = "arn:aws:lambda:us-east-1:123456789012:function:{}"
EC2_ARN = "arn:aws:ec2:us-east-1:123456789012:instance/{}"
ASG_ARN = ("arn:aws:autoscaling:us-east-1:123456789012:autoScalingGroup:"
           "11111111-2222-3333-4444-555555555555:autoScalingGroupName/{}")
STOP = {"spendfuse:stoppable": "true"}
PROTECT = {"spendfuse:stoppable": "true", "spendfuse:protected": "true"}
