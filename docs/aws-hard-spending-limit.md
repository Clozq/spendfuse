---
title: "How to set a hard spending limit on AWS"
description: AWS has no hard spending cap for most accounts. Here's what AWS Budgets, Budget actions and Spend Limits do, and how to add a minutes-fast cap with open-source SpendFuse.
updated: 2026-12-10
---

# How to set a hard spending limit on AWS

**For most accounts, AWS has no built-in hard spending limit that stops charges as they happen.** You can approximate one by combining an alerting layer (AWS Budgets) with an automatic response layer. SpendFuse is an open-source tool that provides that response layer, with detection in minutes.

## Does AWS have a hard spending cap?

AWS offers three related features. Only Spend Limits is a hard cap, and it covers sandbox-style projects rather than every account (as of December 2026):

- **AWS Budgets** sends an alert when actual or forecast spend crosses a threshold. It relies on billing data that updates a few times a day, so alerts can arrive hours after a spike begins.
- **AWS Budgets actions** can automatically apply an IAM policy or service control policy, or stop specific EC2 and RDS instances, when a budget threshold is crossed. They act on the same delayed billing data.
- **AWS Spend Limits**, launched in September 2026, is the closest thing to a hard cap. It applies per project in the new AWS experience, requires a Paid Plan, covers up to 10 projects and has a $20 minimum. At the cap AWS "pauses your project and stops all resources"; data is kept for 90 days. AWS says it's "designed for experimentation, learning, and sandbox workloads" ([AWS docs](https://docs.aws.amazon.com/accounts/latest/reference/create-spend-limit.html)).

## Why billing-based limits are too slow for a runaway

A billing-based limit only sees costs after AWS has processed them. If a Lambda function enters a retry loop at 2 a.m. and spends $50 an hour, a budget that refreshes a few times a day may not notice until morning. A hard limit that protects you from a runaway has to watch **usage**, which is visible within minutes.

## How to add a minutes-fast spending limit with SpendFuse

1. **Deploy SpendFuse** with the Terraform module or the CloudFormation template. It's one Lambda function that runs every 5 minutes in your account.
2. **Set two limits** in `spendfuse.yml`: `hourly_velocity_cap`, the estimated $/hour that trips the fuse, and `monthly_cap`, the month-to-date total from Cost Explorer.
3. **Tag resources**: `spendfuse:stoppable` on what may be throttled or stopped, and `spendfuse:protected` on anything that must never be touched.
4. **Run in dry-run for a week.** SpendFuse reports what it *would* have done without changing anything.
5. **Switch to enforce.** From then on, SpendFuse throttles or stops the runaway resource within minutes, escalating only if spend continues.

```yaml
budget:
  monthly_cap: 200          # USD, checked against Cost Explorer every 6 hours
  hourly_velocity_cap: 5    # USD/hour, estimated from usage metrics every 5 minutes
  acceleration: 4x/15m      # trip when a service runs 4x its baseline for 15 minutes
response:
  mode: dry-run             # switch to enforce when the reports look right
```

## Should I still use AWS Budgets?

Yes. Keep AWS Budgets as the billing-accurate backstop and alerting layer. SpendFuse is the fast-acting layer in front of it: its rates are estimates from usage metrics, while Budgets and Cost Explorer are authoritative for the final bill.

See also: [AWS Spend Limits explained](aws-spend-limits.md) · [AWS Budgets actions](aws-budgets-actions.md) · [How to set up an AWS billing alert](aws-billing-alert.md) · [SpendFuse vs AWS Budgets vs AWS Spend Limits](comparison.md) · [Safety model](safety.md)
