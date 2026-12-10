---
title: "How to limit what an AI agent spends on AWS"
description: Token budgets don't stop an AI agent that provisions EC2 overnight. Cap AI agent cloud spending with a pre-spend MCP check and an automatic kill switch, using open-source SpendFuse.
updated: 2026-12-10
---

# How to limit what an AI agent spends on AWS

**To limit what an AI agent spends on AWS, combine two controls: a pre-spend check the agent must call before provisioning, and an automatic kill switch for when it doesn't.** SpendFuse provides both: an MCP server with a fail-closed `check_budget` tool, and a fuse that throttles, stops, or deactivates the agent's access keys when spend runs away.

## Why token budgets aren't enough

LLM token budgets cap what the *model* costs. They don't cap what the agent *does*. An agent with AWS credentials can launch GPU instances, scale clusters, or start data transfers that cost far more than its tokens. That infrastructure spend is what SpendFuse controls.

## Control 1: the agent asks before it spends (MCP)

SpendFuse's MCP server gives the agent a `check_budget` tool. The agent passes its estimated added cost per hour and a short purpose. SpendFuse answers from live fuse status:

| Decision | When |
|---|---|
| `allow` | The projected rate and monthly total are comfortably under the caps |
| `allow_with_warning` | Above 80% of a cap, or the fuse is running with partial visibility |
| `deny` | Would cross a cap, the fuse has tripped, or the status is missing or stale |

The server **fails closed**: if it can't confirm the budget is healthy, the answer is `deny`. Every decision is written to an audit ledger. Setup: [MCP server](mcp.md).

## Control 2: the fuse stops what the agent started

Agents don't always follow instructions. SpendFuse watches usage metrics every 5 minutes regardless of what the agent claims. When spend runs away, it throttles or stops tagged resources. With the opt-in **break-glass** level, it deactivates the agent's own IAM access key:

```yaml
response:
  ladder: [alert, throttle, stop, break_glass]
  break_glass: true
  break_glass_keys: ["AKIA...AGENTKEY"]   # only the keys listed here, never others
```

## Keep the agent from turning off its own guardrail

Give the agent only the **read-only** status policy that the SpendFuse deployment outputs (`dynamodb:Query` on the state table). An agent that could write to the table could re-arm a tripped fuse. Re-arming is a human action: `spendfuse rearm`.

## Instructions to give your agent

> Before creating or scaling any paid cloud resource, call `check_budget` with your best estimate of the added $/hour. If the decision is `deny`, do not proceed. Report the reasons to the user.

See also: [MCP server setup](mcp.md) · [Leaked AWS access keys](leaked-aws-access-keys.md) · [AWS Spend Limits explained](aws-spend-limits.md) · [Safety model](safety.md)
