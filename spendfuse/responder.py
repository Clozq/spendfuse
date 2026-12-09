"""Response ladder + safety model. This file carries the project's reputation.

Safety invariants (enforced in code AND by tests):
  1. Every AWS call goes through SafeCaller, which only permits ALLOWED_CALLS.
  2. No allowed call destroys data. Calls with destructive verbs are refused,
     except the single documented, reversible config exception below.
  3. Dry-run (the default) never invokes a mutating call — only plans.
  4. Resources carrying a protected tag are excluded at discovery AND
     re-checked immediately before every mutating call (double guard).
  5. Every applied change records its prior state so `restore` can undo it.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, replace
from typing import Callable, Dict, List, Optional, Tuple

from .config import Config
from .events import AuditRecord, Level, PlannedChange, Trip
from .state import InMemoryState

READ_CALLS = frozenset({
    "tag.get_resources",
    "lambda.get_function_concurrency",
    "autoscaling.describe_auto_scaling_groups",
    "ec2.describe_instances",
})
MUTATING_CALLS = frozenset({
    "lambda.put_function_concurrency",
    "lambda.delete_function_concurrency",   # see exception note below
    "autoscaling.update_auto_scaling_group",
    "ec2.stop_instances",
    "ec2.start_instances",
    "iam.update_access_key",
})
ALLOWED_CALLS = READ_CALLS | MUTATING_CALLS

DESTRUCTIVE_VERBS = ("terminate", "delete", "purge", "destroy", "remove", "empty")
# The one exception: removing a *concurrency setting* we ourselves added is
# how a throttled function is restored to unreserved concurrency. It deletes
# a config value, never a resource or data. Any new exception needs review.
REVIEWED_EXCEPTIONS = frozenset({"lambda.delete_function_concurrency"})


class SafetyViolation(RuntimeError):
    pass


class SafeCaller:
    """The only path to AWS. clients: {"lambda": ..., "ec2": ..., ...}."""

    def __init__(self, clients: Dict[str, object], dry_run: bool) -> None:
        self._clients = clients
        self.dry_run = dry_run
        self.calls: List[Tuple[str, Dict]] = []  # recorder for tests & audit

    def call(self, api_call: str, **kwargs):
        if api_call not in ALLOWED_CALLS:
            raise SafetyViolation(f"call not on the frozen allow-list: {api_call}")
        method = api_call.split(".", 1)[1]
        if any(v in method for v in DESTRUCTIVE_VERBS) and api_call not in REVIEWED_EXCEPTIONS:
            raise SafetyViolation(f"destructive call refused: {api_call}")
        if self.dry_run and api_call in MUTATING_CALLS:
            raise SafetyViolation(f"mutating call attempted in dry-run: {api_call}")
        service = api_call.split(".", 1)[0]
        self.calls.append((api_call, kwargs))
        return getattr(self._clients[service], method)(**kwargs)


@dataclass(frozen=True)
class Target:
    arn: str
    service: str        # "lambda" | "ec2" | "autoscaling"
    resource_id: str
    tags: Dict[str, str]


def _parse_arn(arn: str) -> Tuple[str, str]:
    parts = arn.split(":")
    service = parts[2]
    if service == "lambda":
        return "lambda", parts[6]
    if service == "ec2":
        return "ec2", parts[5].split("/", 1)[1]
    if service == "autoscaling":
        return "autoscaling", arn.split("autoScalingGroupName/", 1)[1]
    return service, parts[-1]


def is_protected(tags: Dict[str, str], protected_tags: List[str]) -> bool:
    for pt in protected_tags:
        key, _, value = pt.partition("=")
        if key in tags and (not value or tags[key] == value):
            return True
    return False


def discover_targets(caller: SafeCaller, config: Config) -> List[Target]:
    """Tagged-stoppable resources, minus protected ones (guard #1)."""
    resp = caller.call(
        "tag.get_resources",
        TagFilters=[{"Key": config.stoppable_tag}],
        ResourceTypeFilters=["lambda:function", "ec2:instance", "autoscaling:autoScalingGroup"],
    )
    targets: List[Target] = []
    for item in resp.get("ResourceTagMappingList", []):
        tags = {t["Key"]: t["Value"] for t in item.get("Tags", [])}
        if is_protected(tags, config.protected_tags):
            continue
        service, rid = _parse_arn(item["ResourceARN"])
        targets.append(Target(arn=item["ResourceARN"], service=service, resource_id=rid, tags=tags))
    return targets


def _guard(target: Target, config: Config) -> None:
    """Guard #2, immediately before any mutation."""
    if is_protected(target.tags, config.protected_tags):
        raise SafetyViolation(f"refusing to touch protected resource {target.arn}")
    if config.stoppable_tag not in target.tags:
        raise SafetyViolation(f"refusing to touch untagged resource {target.arn}")


# ---------------------------------------------------------------- actions ---
# Each action: plan(targets) -> [PlannedChange]; apply(...) -> AuditRecord;
# revert(record). Same shape for every action (shelf).

class ThrottleLambda:
    name, level = "throttle_lambda", Level.THROTTLE

    def plan(self, targets: List[Target], config: Config) -> List[PlannedChange]:
        return [PlannedChange(self.name, "lambda.put_function_concurrency", t.resource_id,
                              f"set reserved concurrency of Lambda {t.resource_id} to 0")
                for t in targets if t.service == "lambda"]

    def apply(self, caller: SafeCaller, t: Target, config: Config) -> AuditRecord:
        _guard(t, config)
        prior = caller.call("lambda.get_function_concurrency", FunctionName=t.resource_id)
        prior_val = prior.get("ReservedConcurrentExecutions")
        caller.call("lambda.put_function_concurrency", FunctionName=t.resource_id,
                    ReservedConcurrentExecutions=0)
        return AuditRecord(self.name, "lambda.put_function_concurrency", t.resource_id,
                           {"reserved": "" if prior_val is None else str(prior_val)},
                           applied=True, timestamp=time.time())

    def revert(self, caller: SafeCaller, rec: AuditRecord) -> None:
        if rec.prior_state.get("reserved"):
            caller.call("lambda.put_function_concurrency", FunctionName=rec.resource_id,
                        ReservedConcurrentExecutions=int(rec.prior_state["reserved"]))
        else:
            caller.call("lambda.delete_function_concurrency", FunctionName=rec.resource_id)


class ScaleAsgToZero:
    name, level = "scale_asg_to_zero", Level.THROTTLE

    def plan(self, targets: List[Target], config: Config) -> List[PlannedChange]:
        return [PlannedChange(self.name, "autoscaling.update_auto_scaling_group", t.resource_id,
                              f"scale Auto Scaling group {t.resource_id} to 0 (min/desired)")
                for t in targets if t.service == "autoscaling"]

    def apply(self, caller: SafeCaller, t: Target, config: Config) -> AuditRecord:
        _guard(t, config)
        resp = caller.call("autoscaling.describe_auto_scaling_groups",
                           AutoScalingGroupNames=[t.resource_id])
        grp = resp["AutoScalingGroups"][0]
        caller.call("autoscaling.update_auto_scaling_group", AutoScalingGroupName=t.resource_id,
                    MinSize=0, DesiredCapacity=0)
        return AuditRecord(self.name, "autoscaling.update_auto_scaling_group", t.resource_id,
                           {"min": str(grp["MinSize"]), "desired": str(grp["DesiredCapacity"])},
                           applied=True, timestamp=time.time())

    def revert(self, caller: SafeCaller, rec: AuditRecord) -> None:
        caller.call("autoscaling.update_auto_scaling_group", AutoScalingGroupName=rec.resource_id,
                    MinSize=int(rec.prior_state["min"]),
                    DesiredCapacity=int(rec.prior_state["desired"]))


class StopEc2:
    name, level = "stop_ec2", Level.STOP

    def plan(self, targets: List[Target], config: Config) -> List[PlannedChange]:
        return [PlannedChange(self.name, "ec2.stop_instances", t.resource_id,
                              f"STOP (not terminate) EC2 instance {t.resource_id}")
                for t in targets if t.service == "ec2"]

    def apply(self, caller: SafeCaller, t: Target, config: Config) -> AuditRecord:
        _guard(t, config)
        caller.call("ec2.stop_instances", InstanceIds=[t.resource_id])
        return AuditRecord(self.name, "ec2.stop_instances", t.resource_id,
                           {"state": "running"}, applied=True, timestamp=time.time())

    def revert(self, caller: SafeCaller, rec: AuditRecord) -> None:
        caller.call("ec2.start_instances", InstanceIds=[rec.resource_id])


class DeactivateKeys:
    """Break-glass. Opt-in only, explicit key allow-list only."""

    name, level = "deactivate_access_keys", Level.BREAK_GLASS

    def plan(self, targets: List[Target], config: Config) -> List[PlannedChange]:
        if not (config.response.break_glass and config.response.break_glass_keys):
            return []
        return [PlannedChange(self.name, "iam.update_access_key", key,
                              f"deactivate IAM access key {key} (break-glass)")
                for key in config.response.break_glass_keys]

    def apply_key(self, caller: SafeCaller, key: str, config: Config) -> AuditRecord:
        if not config.response.break_glass or key not in config.response.break_glass_keys:
            raise SafetyViolation(f"break-glass not authorized for key {key}")
        caller.call("iam.update_access_key", AccessKeyId=key, Status="Inactive")
        return AuditRecord(self.name, "iam.update_access_key", key, {"status": "Active"},
                           applied=True, timestamp=time.time())

    def revert(self, caller: SafeCaller, rec: AuditRecord) -> None:
        caller.call("iam.update_access_key", AccessKeyId=rec.resource_id, Status="Active")


ACTIONS = [ThrottleLambda(), ScaleAsgToZero(), StopEc2(), DeactivateKeys()]
_BY_NAME = {a.name: a for a in ACTIONS}


class Responder:
    def __init__(self, caller: SafeCaller, config: Config, state: InMemoryState) -> None:
        self._caller = caller
        self._config = config
        self._state = state
        self.last_scope = "none"

    def respond(self, trip: Trip, levels: Optional[List[Level]] = None,
                widen: bool = False, exclude: Optional[set] = None) -> List[PlannedChange]:
        """Run the given ladder levels (default: every configured level up to the
        trip's). Returns the plan; applies it unless dry-run.

        Targeting: with `targeting: offenders` and widen=False, only tagged
        resources named as offenders in the trip are acted on (falling back to
        every tagged resource if none of the offenders is tagged). Escalations
        pass widen=True: if spend continued, act on everything tagged.

        `exclude` lists resource ids already acted on in this incident: acting
        twice would record an already-throttled state as "prior", and restore
        would then put back the throttle instead of the original."""
        if levels is None:
            levels = [lvl for lvl in self._config.response.ladder if lvl <= trip.level]
        levels = [lvl for lvl in levels
                  if lvl > Level.ALERT and lvl in self._config.response.ladder]
        self.last_scope = "none"
        if not levels:
            return []
        targets = discover_targets(self._caller, self._config)
        targets, self.last_scope = self._focus(targets, trip, widen)
        if exclude:
            targets = [t for t in targets if t.resource_id not in exclude]
        by_resource = {t.resource_id: t for t in targets}
        stamp = trip.created_at  # the engine's clock, so incidents compare consistently
        planned: List[PlannedChange] = []
        for action in ACTIONS:
            if action.level not in levels:
                continue
            for change in action.plan(targets, self._config):
                if exclude and change.resource_id in exclude:
                    continue  # e.g. a break-glass key already deactivated this incident
                planned.append(change)
                if self._config.response.dry_run:
                    self._state.append_audit(AuditRecord(
                        change.action, change.api_call, change.resource_id, {},
                        applied=False, timestamp=stamp))
                    continue
                if isinstance(action, DeactivateKeys):
                    rec = action.apply_key(self._caller, change.resource_id, self._config)
                else:
                    rec = action.apply(self._caller, by_resource[change.resource_id], self._config)
                self._state.append_audit(replace(rec, timestamp=stamp))
        return planned

    def _focus(self, targets: List[Target], trip: Trip, widen: bool) -> Tuple[List[Target], str]:
        if widen or self._config.response.targeting == "all":
            return targets, "all tagged"
        offenders = {o for est in trip.estimates for o in est.offenders}
        focused = [t for t in targets if t.resource_id in offenders]
        if focused:
            return focused, "offenders"
        return targets, "all tagged (no tagged offender found)"


def restore(caller: SafeCaller, records: List[AuditRecord],
            on_error: Optional[Callable[[AuditRecord, Exception], None]] = None) -> int:
    """Undo applied records newest-first. Returns count reverted."""
    count = 0
    for rec in sorted((r for r in records if r.applied), key=lambda r: -r.timestamp):
        try:
            _BY_NAME[rec.action].revert(caller, rec)
            count += 1
        except Exception as exc:  # keep going; report every failure
            if on_error:
                on_error(rec, exc)
            else:
                raise
    return count
