---
title: "SpendFuse — open-source kill switch for your AWS bill"
description: SpendFuse detects runaway AWS spend in minutes and throttles or stops the resource causing it before the bill arrives. Open source, runs in your account, never deletes.
updated: 2026-12-10
---

# SpendFuse: an open-source kill switch for your AWS bill

**SpendFuse is an open-source AWS spending kill switch. It detects runaway cloud spend within minutes and automatically throttles or stops the resource causing it, before the bill arrives.** It runs in your own AWS account, starts in dry-run mode, and stops resources without ever deleting them.

## What problem does SpendFuse solve?

Most AWS accounts have no hard spending cap, and AWS Budgets alerts rely on billing data that lags by hours. A Lambda function stuck in a retry loop, a forgotten GPU instance, or an AI agent provisioning infrastructure overnight can spend thousands of dollars before any alert fires. SpendFuse watches usage metrics instead, which lag by minutes, and acts on the runaway resource directly.

## Key facts

| | |
|---|---|
| License | Apache-2.0 |
| Cloud | AWS (GCP and Azure on the roadmap) |
| Runs as | One Lambda function every 5 minutes, in your account |
| Detection | Velocity cap ($/hour) + acceleration (4× baseline for 15 minutes) |
| Response | Graduated: alert → throttle → stop → opt-in key deactivation |
| Safety | Dry-run by default · stop, never delete · protected tags enforced in code and IAM |
| AI agents | MCP server with a fail-closed `check_budget` tool |
| Running cost | Typically a few dollars a month or less |
| Requirements | Python 3.9+ for the CLI; Terraform or CloudFormation to deploy |

![SpendFuse demo: a simulated Lambda retry loop accelerates, the fuse trips after 25 minutes, and SpendFuse throttles the offending function](assets/demo.gif)

## Quickstart

```bash
pip install git+https://github.com/Clozq/spendfuse
spendfuse simulate               # watch the fuse trip on a simulated runaway; no AWS needed
```

To deploy, use the [Terraform module or the CloudFormation template](https://github.com/Clozq/spendfuse#quickstart), then tag what SpendFuse may act on with `spendfuse:stoppable` and what it must never touch with `spendfuse:protected`.

## Read next

- [How to set a hard spending limit on AWS](aws-hard-spending-limit.md)
- [How to stop a runaway AWS bill](stop-runaway-aws-bill.md)
- [How to limit what an AI agent spends on AWS](ai-agent-budget.md)
- [AWS Spend Limits explained](aws-spend-limits.md)
- AWS cost guides: [billing alerts](aws-billing-alert.md) · [Budgets actions](aws-budgets-actions.md) · [unexpected bill](unexpected-aws-bill.md) · [Free Tier charges](aws-free-tier-charges.md) · [Lambda loops](lambda-recursive-loop-cost.md) · [NAT gateway costs](nat-gateway-cost.md) · [leaked access keys](leaked-aws-access-keys.md)
- [SpendFuse vs AWS Budgets vs AWS Spend Limits](comparison.md)
- [Open-source AWS cost tools compared](open-source-aws-cost-tools.md)
- [Safety model](safety.md) · [FAQ](faq.md) · [MCP server setup](mcp.md)
