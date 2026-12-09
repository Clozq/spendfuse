---
title: SpendFuse MCP server — a budget check for AI agents (Claude Code, Cursor)
description: Set up the SpendFuse MCP server so AI agents call check_budget before provisioning AWS resources. Fail-closed allow/warn/deny decisions with an audit ledger.
updated: 2026-12-10
---

# SpendFuse MCP server: a budget check for AI agents

**The SpendFuse MCP server gives AI agents a `check_budget` tool to call before they provision paid AWS resources.** It answers `allow`, `allow_with_warning`, or `deny` from the live fuse status, and denies whenever it can't confirm the budget is healthy.

## Tools

| Tool | Input | Output |
|---|---|---|
| `check_budget` | `estimated_usd_per_hour` (number), `purpose` (string), `estimated_hours` (optional, default 1) | `allow` · `allow_with_warning` · `deny`, with reasons and the projected rate |
| `fuse_status` | — | Current estimated $/hr, caps, month-to-date, and whether the fuse has tripped |

### Decision rules

1. Status missing → **deny** (fail closed: is SpendFuse running?)
2. Status older than 15 minutes → **deny** (it won't guess)
3. Fuse tripped → **deny** until a human runs `spendfuse rearm`
4. Current rate + estimate ≥ velocity cap → **deny** (this action would trip the fuse)
5. Month-to-date + estimate × hours ≥ monthly cap → **deny**
6. Either projection ≥ 80% of its cap, or the fuse is degraded (partial visibility) → **allow_with_warning**
7. Otherwise → **allow**

Every decision is appended to the `--ledger` file as JSONL, which gives you an audit trail of what your agents asked for and why.

## Setup

**Claude Code**

```bash
claude mcp add spendfuse -- spendfuse mcp --status-table spendfuse-state --ledger ~/.spendfuse/decisions.jsonl
```

**Cursor / any stdio MCP client** (`mcp.json`):

```json
{
  "mcpServers": {
    "spendfuse": {
      "command": "spendfuse",
      "args": ["mcp", "--status-table", "spendfuse-state", "--ledger", "decisions.jsonl"]
    }
  }
}
```

## Try it without AWS

```bash
spendfuse simulate --status-out status.json   # trips the fuse, writes status
spendfuse mcp --status-file status.json       # now any check_budget call is denied
```

## Live status from a deployed fuse

Point the server at the deployed fuse's DynamoDB state table (the `state_table` output of Terraform, or `StateTable` in CloudFormation):

```bash
spendfuse mcp --status-table spendfuse-state --ledger ~/.spendfuse/decisions.jsonl
```

Give the agent's AWS role **only** the read-only policy the deployment outputs (`agent_status_reader_policy_arn` / `AgentStatusReaderPolicyArn`), which grants `dynamodb:Query` on that one table. An agent that could write to the table could re-arm a tripped fuse itself. If the table can't be read, `check_budget` denies (fail closed).

For local demos, `--status-file` reads a JSON snapshot, such as the simulator's `--status-out`.

## Tell your agent to use it

Add to your agent's instructions:

> Before creating or scaling any paid cloud resource, call `check_budget` with your best estimate of the added $/hour. If the decision is `deny`, do not proceed. Report the reasons to the user.
