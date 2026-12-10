---
title: "SpendFuse safety model — stop, never delete"
description: How SpendFuse guarantees it cannot delete resources or touch protected ones, with guards in code, IAM and tests, plus a dead-man's switch if the fuse itself stops running.
updated: 2026-12-10
---

# SpendFuse safety model

**SpendFuse cannot delete or terminate anything, and it cannot touch a resource tagged `spendfuse:protected`. Both guarantees are enforced independently in code, in IAM, and in tests.** A kill switch is only useful if you trust it, so this page lists every guard.

## The guarantees

| Guarantee | Enforced in code | Enforced in IAM | Tested |
|---|---|---|---|
| Never deletes or terminates | A frozen allow-list of AWS calls; destructive verbs are refused | Delete/terminate permissions aren't granted | ✅ |
| Dry-run changes nothing | The call gate refuses every mutating call in dry-run | — | ✅ |
| Protected resources are untouched | Checked at discovery and again before every call | Explicit `Deny` on resources tagged `spendfuse:protected` | ✅ |
| Only tagged resources are acted on | Untagged targets are refused | Changes allowed only with the `spendfuse:stoppable` tag | ✅ |
| Every action is reversible | Prior state recorded; `spendfuse restore` | — | ✅ |
| Never acts twice on a resource per incident | Already-acted resources are excluded from escalation | — | ✅ |
| Break-glass only when opted in | Requires `break_glass: true` **and** an explicit key list | `iam:UpdateAccessKey` granted only when enabled | ✅ |

The one reviewed exception is `lambda:DeleteFunctionConcurrency`. It removes a *concurrency setting* SpendFuse added, which is how a throttled function returns to normal. It deletes no resource or data.

## The fuse is latched

Once tripped, SpendFuse stays tripped. The MCP server keeps denying new agent spend until a human runs `spendfuse rearm`. Re-arming doesn't undo actions; `spendfuse restore` does, and `--preview` shows what it would change first.

## Dead-man's switch

A guardrail that silently stopped is worse than none. Both deployments create CloudWatch alarms that notify you when:

- the SpendFuse function **errors**,
- the SpendFuse function **hasn't run for 15 minutes** (missing data counts as an alarm),
- SpendFuse is running **degraded**: a collector, notifier or Cost Explorer call is failing, so it has partial visibility.

## Graduated, never binary

A fresh trip starts at the lowest acting rung and targets only the resources driving the spend. SpendFuse escalates one rung at a time, every 10 minutes, and only while spend continues. Only an extreme spike (3× the hourly cap) or a breached monthly cap goes straight to the top rung.

## Report a safety bug

Safety bugs are security bugs. Report them privately; see [SECURITY.md](https://github.com/Clozq/spendfuse/blob/main/SECURITY.md).
