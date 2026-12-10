# SpendFuse ⚡ — an open-source kill switch for your AWS bill

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-clozq-spendfuse-7fdbc999/badge.svg)](https://www.tensorblock.co/mcp/servers/github-clozq-spendfuse-7fdbc999)

[![CI](https://github.com/Clozq/spendfuse/actions/workflows/ci.yml/badge.svg)](https://github.com/Clozq/spendfuse/actions/workflows/ci.yml) [![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE) [![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](pyproject.toml) [![MCP server](https://img.shields.io/badge/MCP-check__budget-orange)](docs/mcp.md)

**SpendFuse is an open-source AWS spending kill switch. It detects runaway cloud spend within minutes and automatically throttles or stops the resource causing it, before the bill arrives.** It runs in your own AWS account, starts in dry-run mode, and stops resources without ever deleting them. It also ships an MCP server so AI agents can check the budget before they spend.

*The hard cap for every account AWS Spend Limits leaves out.*

[Docs](https://clozq.github.io/spendfuse/) · [Quickstart](#quickstart) · [How it compares](https://clozq.github.io/spendfuse/comparison/) · [FAQ](#faq) · [MCP for AI agents](docs/mcp.md)

![SpendFuse demo: the simulator shows a Lambda retry loop's spend accelerating from $1.04/hr to $4.59/hr, the fuse tripping after 25 minutes, and SpendFuse throttling the offending function](https://raw.githubusercontent.com/Clozq/spendfuse/main/docs/assets/demo.gif)

```text
$ spendfuse simulate
  t+  5m  $    1.04/hr  ####
  t+ 10m  $    1.42/hr  #####
  t+ 15m  $    2.04/hr  ########
  t+ 20m  $    3.02/hr  ############
  t+ 25m  $    4.59/hr  ##################

Fuse tripped 25 minutes after the runaway began (simulated; reason: acceleration).
lambda at $4.59/hr is 11.3x its baseline ($0.41/hr), sustained 15m

DRY-RUN — would do:
• [throttle_lambda] set reserved concurrency of Lambda webhook-retry-loop to 0
```

## Why do AWS bills run away?

AWS bills run away because nothing stops spending while it happens. Most AWS accounts still have no hard spending cap, and alerts from AWS Budgets and Cost Explorer are based on billing data that lags by hours. A misconfigured Lambda loop, a forgotten GPU instance, or an AI agent provisioning infrastructure overnight can spend thousands of dollars before the first alert fires.

SpendFuse closes that gap. It watches **usage metrics**, which lag by minutes, not **billing data**, which lags by hours.

## Quickstart

| Path | Steps |
|---|---|
| **Try it now** (no AWS account needed) | `pip install git+https://github.com/Clozq/spendfuse && spendfuse simulate` |
| **Terraform** | `scripts/build_lambda.sh my-spendfuse.yml` → `cd deploy/terraform && terraform apply -var slack_webhook=…` |
| **CloudFormation** | Upload the release zip to S3 → deploy `deploy/cloudformation/spendfuse.yaml` → set caps in the console |

Then tag what SpendFuse may act on:

```bash
aws ec2 create-tags --resources i-0abc --tags Key=spendfuse:stoppable,Value=true
aws ec2 create-tags --resources i-0db1 --tags Key=spendfuse:protected,Value=true   # never touched
```

Leave SpendFuse in dry-run for a week, read its "would have done" reports, then set `response.mode: enforce`.

## How does SpendFuse detect a runaway bill?

SpendFuse runs every 5 minutes as a Lambda function in your account. It converts CloudWatch usage metrics (Lambda GB-seconds, EC2 instance-hours, NAT gateway gigabytes) into an estimated dollars-per-hour rate with a bundled price map, and trips on either of two signals:

- **Velocity cap:** the estimated rate crosses your $/hour limit.
- **Acceleration:** a service runs at 4× its learned baseline for 15 minutes, which catches a runaway long before it reaches the cap.

A slower check compares Cost Explorer's month-to-date total against your monthly cap every 6 hours. Cost Explorer bills each API call, so polling it more often would cost more than SpendFuse saves.

## What does SpendFuse do when it trips?

SpendFuse climbs a **graduated, latched response ladder**, one rung at a time:

| Level | Action | Reversible |
|---|---|---|
| 1 · alert | Slack/SNS/email naming the offending resource and its estimated $/hr | — |
| 2 · throttle | Lambda reserved concurrency → 0; Auto Scaling group → 0 | ✅ `spendfuse restore` |
| 3 · stop | EC2 **stop** (never terminate) | ✅ |
| 4 · break-glass | Deactivate the IAM keys you list, e.g. your AI agent's key. Opt-in only. | ✅ |

A fresh trip starts at the first acting rung and targets **only the resources driving the spend**. If spend continues for 10 more minutes, SpendFuse escalates one rung and widens to every tagged resource. An extreme spike (3× the cap) goes straight to the top rung. Once tripped, the fuse stays tripped until a human runs `spendfuse rearm`.

## Is SpendFuse safe to run in production?

SpendFuse is designed so it cannot destroy anything, and that's enforced in three independent places:

- **In code:** every AWS call goes through one gate with a frozen allow-list. Calls named terminate or delete are refused, and in dry-run (the default) every mutating call is refused.
- **In IAM:** the [generated policy](deploy/iam-policy.json) allows changes only on resources tagged `spendfuse:stoppable`, and explicitly **denies** any change to resources tagged `spendfuse:protected`, so even a SpendFuse bug can't touch them.
- **In tests:** the safety model has its own test suite, and CI fails if the IAM policy and the code ever drift apart.

Every action records the resource's prior state, so `spendfuse restore` puts things back exactly. If SpendFuse itself stops running or starts erroring, CloudWatch alarms page you. More in [docs/safety.md](docs/safety.md).

## How do I stop an AI agent from overspending on AWS?

Point the agent at SpendFuse's MCP server and tell it to call `check_budget` before provisioning anything:

```bash
spendfuse mcp --status-table spendfuse-state --ledger decisions.jsonl
```

`check_budget(estimated_usd_per_hour, purpose)` returns `allow`, `allow_with_warning`, or `deny` with reasons. It **fails closed**: if the fuse status is missing or stale, or the fuse has tripped, the answer is `deny`. The agent gets a read-only IAM policy, so it can't re-arm the fuse itself. Setup for Claude Code, Cursor and other MCP clients is in [docs/mcp.md](docs/mcp.md).

## How does SpendFuse compare to AWS Budgets and Spend Limits?

| | AWS Budgets (+ actions) | AWS Spend Limits | **SpendFuse** |
|---|---|---|---|
| Signal | Billing data (hours old) | Billing data (a type of AWS Budget) | **Usage metrics (minutes old)** + billing data |
| Detects a sudden spike | After billing data updates | At the monthly cap | **Rate and acceleration triggers** |
| Response | Apply an IAM/SCP policy or stop EC2/RDS | Pause the whole project and stop all its resources | **Graduated ladder:** offenders first, escalation, reversible |
| Availability | All accounts | Projects in the new AWS experience, Paid Plan, up to 10 projects | **Any account, deployed in 5 minutes** |
| AI agent pre-spend check | — | — | **MCP `check_budget`** |
| Open source | — | — | **Apache-2.0** |

SpendFuse complements AWS Budgets rather than replacing it: keep Budgets as the billing-accurate backstop. Full comparison: [docs/comparison.md](docs/comparison.md).

## FAQ

**Does AWS have a hard spending limit?**
Not for most accounts. AWS Budgets sends alerts and can run actions, but it relies on billing data that updates a few times a day. AWS Spend Limits, launched in September 2026, caps monthly spend per project (up to 10 projects, Paid Plan only) and stops all of a project's resources at the cap; AWS designed it for experimentation and sandbox workloads. SpendFuse adds a minutes-fast cap to any account.

**Will SpendFuse delete my resources or data?**
No. SpendFuse never deletes or terminates anything: the code refuses destructive calls and the IAM policy doesn't grant them. It only throttles and stops resources you've tagged `spendfuse:stoppable`, records their prior state, and `spendfuse restore` undoes every action.

**How fast does SpendFuse detect a runaway?**
In the bundled simulation, SpendFuse trips 25 minutes after a Lambda loop starts compounding, and within 55 minutes on a slow ramp that grows 15% every 5 minutes. Real detection depends on CloudWatch metric delivery, which typically adds a few minutes.

**How much does SpendFuse cost to run?**
Usually a few dollars a month or less. SpendFuse is one Lambda function running every 5 minutes, a pay-per-request DynamoDB table, and a Cost Explorer query every 6 hours, which is about $1.20/month at $0.01 per request. CloudWatch metric reads add a small amount on top.

**Which AWS services does SpendFuse cover?**
Version 0.1 measures Lambda, EC2 and NAT gateway spend, and can throttle Lambda functions and Auto Scaling groups and stop EC2 instances. Cost Explorer's monthly check covers every service. New collectors (SageMaker, RDS, Bedrock) follow one small template; see [CONTRIBUTING](CONTRIBUTING.md).

**Does SpendFuse work with GCP or Azure?**
Not yet. SpendFuse 0.1 is AWS-only. GCP and Azure adapters are on the roadmap.

## Honest limits

- Rates are **estimates** from usage metrics and a bundled price map; Cost Explorer is authoritative. Every alert says so.
- Detection takes minutes, not seconds.
- v0.1 measures Lambda, EC2 and NAT directly; other services are covered only by the slower monthly check.

## Wall of saved bills

*Did SpendFuse catch something? [Tell us](../../issues/new?template=saved-bill.md) and you'll be added here.*

## Roadmap

GCP adapter · Azure adapter · more collectors (SageMaker, RDS, Bedrock) · price-map auto-refresh from the AWS Price List API · integrations with LLM token guards.

<!-- mcp-name: io.github.Clozq/spendfuse -->

## License

SpendFuse is licensed under Apache-2.0 and built by [CLozq](https://github.com/Clozq). If you use SpendFuse in research or writing, see [CITATION.cff](CITATION.cff).
