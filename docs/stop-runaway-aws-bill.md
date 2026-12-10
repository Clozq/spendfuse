---
title: How to stop a runaway AWS bill (Lambda loops, forgotten GPUs, NAT surprises)
description: The fastest way to stop a runaway AWS bill is to detect it from usage metrics and throttle the offending resource. Step-by-step, with the open-source SpendFuse kill switch.
updated: 2026-12-10
---

# How to stop a runaway AWS bill

**To stop a runaway AWS bill, find the resource driving the spend and throttle or stop it. Lambda's reserved concurrency set to 0 halts a function instantly, and an EC2 stop (not terminate) halts compute charges.** SpendFuse automates both: it spots the runaway from usage metrics within minutes and acts only on the offending resource.

## If your bill is running away right now

1. **Find the service.** Open Cost Explorer, group by service, granularity Daily or Hourly, and look at the last 24 hours.
2. **Lambda loop:** set reserved concurrency to 0 with `aws lambda put-function-concurrency --function-name NAME --reserved-concurrent-executions 0`. This stops new invocations immediately and is fully reversible.
3. **EC2 or GPU instances:** `aws ec2 stop-instances --instance-ids i-...`. Stopping ends compute charges and keeps the disk. Don't terminate in a panic.
4. **Auto Scaling group:** set min and desired capacity to 0, or the group will replace stopped instances.
5. **NAT gateway data:** find the traffic source in VPC Flow Logs. NAT charges per gigabyte processed, so a chatty service behind a NAT can be expensive.
6. **Compromised keys** (unknown resources appearing): deactivate the IAM access key, then contact AWS Support.

## The most common runaway patterns

| Pattern | Why it runs away | What SpendFuse does |
|---|---|---|
| Lambda retry or recursive loop | Each failure triggers more invocations | Sets the function's reserved concurrency to 0 |
| Forgotten GPU instance | Billed every hour it runs, used or not | Stops the instance (never terminates) |
| Auto Scaling group spiral | Scales out on a bad metric | Scales the group to 0 |
| NAT gateway data transfer | Per-GB charge on heavy traffic | Alerts with the gateway and estimated $/hour |
| AI agent provisioning overnight | No human in the loop | Throttles or stops, and denies new spend over MCP |

## How SpendFuse catches a runaway early

SpendFuse learns each service's normal spend rate and trips when a service runs at **4× its baseline for 15 minutes**, or when the total estimated rate crosses your **$/hour cap**. In the bundled simulation, SpendFuse trips 25 minutes after a Lambda loop starts compounding. Its first response targets only the offending resource. If spend continues, SpendFuse escalates one level at a time.

```bash
pip install git+https://github.com/Clozq/spendfuse && spendfuse simulate   # see it happen, no AWS account needed
```

## After the incident

- `spendfuse restore --table spendfuse-state --preview` lists every change SpendFuse made; drop `--preview` to undo them.
- `spendfuse rearm --table spendfuse-state` resets the fuse once you've fixed the cause.

See also: [How to set a hard spending limit on AWS](aws-hard-spending-limit.md) · [Unexpected AWS bill: what to do](unexpected-aws-bill.md) · [Lambda infinite loop](lambda-recursive-loop-cost.md) · [NAT gateway costs](nat-gateway-cost.md) · [Leaked AWS access keys](leaked-aws-access-keys.md) · [Safety model](safety.md)
