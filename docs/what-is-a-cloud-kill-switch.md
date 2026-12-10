---
title: What is a cloud kill switch? (billing kill switch, explained)
description: A cloud kill switch automatically throttles or stops cloud resources when spending runs away. How it works, how it differs from budget alerts, and what makes one safe.
updated: 2026-12-10
---

# What is a cloud kill switch?

**A cloud kill switch is an automated guardrail that throttles or stops cloud resources when spending exceeds a limit, so a runaway workload can't keep running up the bill. SpendFuse is an open-source cloud kill switch for AWS.** Unlike a budget alert, which only notifies a human, a kill switch acts on its own, which matters most at 3 a.m. or when an AI agent is the one spending.

## How is a kill switch different from a budget alert?

A budget alert tells you spending crossed a threshold; a kill switch stops the spending. Alerts depend on someone reading them and acting, often hours later. A kill switch removes that delay: it detects the overspend and throttles or stops the responsible resources automatically, then tells you what it did.

| | Budget alert | Cloud kill switch |
|---|---|---|
| Detects overspend | Yes | Yes |
| Acts automatically | No | Yes: throttle, stop, or revoke access |
| Works while you sleep | Only if someone is on call | Yes |
| Risk | Bill keeps growing until a human responds | Stopping something you needed, so safety design matters |

## What makes a kill switch fast?

A kill switch is only as fast as the data it watches. Billing data in most clouds lags by hours, so a kill switch driven by billing reacts after much of the money is spent. SpendFuse watches **usage metrics** (Lambda compute time, EC2 instance-hours, NAT gateway data), which arrive within minutes, and converts them into an estimated dollars-per-hour rate.

## What makes a kill switch safe?

A kill switch is safe when it can never destroy data and never touch critical systems. The properties to look for:

1. **Stops, never deletes.** Stopping an instance or setting a function's concurrency to 0 is reversible; terminating or deleting is not.
2. **Opt-in scope.** It acts only on resources you've explicitly marked, and never on ones marked protected.
3. **Graduated response.** It starts with the smallest effective action on the resource driving the spend and escalates only if spending continues.
4. **Dry-run first.** It reports what it would do before it's allowed to do it.
5. **Reversible.** It records each resource's prior state and can restore it.
6. **Watched itself.** It alerts you if the kill switch stops running.

SpendFuse implements all six, enforced in its code, in its IAM policy, and in its tests. See the [safety model](safety.md).

## Do I need a kill switch if I use AWS Budgets?

AWS Budgets is the billing-accurate backstop and worth keeping on every account. Add a kill switch when a runaway could cost real money within hours: Lambda-heavy or event-driven workloads, GPU experiments, sandbox and student accounts, and any account where AI agents hold cloud credentials. See [SpendFuse vs AWS Budgets](comparison.md).

See also: [How to stop a runaway AWS bill](stop-runaway-aws-bill.md) · [How to set a hard spending limit on AWS](aws-hard-spending-limit.md) · [Open-source AWS cost tools compared](open-source-aws-cost-tools.md)
