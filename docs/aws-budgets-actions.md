---
title: AWS Budgets actions — automatically stop EC2 or apply a policy when a budget is exceeded
description: How AWS Budgets actions work, how to set one up to stop EC2 or RDS or apply an IAM or SCP policy, what they cost, their limits, and when to add SpendFuse.
updated: 2026-12-10
---

# AWS Budgets actions: stop resources when a budget is exceeded

**AWS Budgets actions run a response when a budget threshold is crossed: they apply an IAM policy or service control policy, or stop specific EC2 or RDS instances. They're the built-in way to act on a budget, but they use billing data that updates up to three times a day, and they act only on instances you list in advance. SpendFuse complements them by detecting runaways from usage metrics within minutes and stopping the resource that's actually driving the spend.**

## What can AWS Budgets actions do?

According to the [AWS Budgets documentation](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-controls.html), an action can:

- **Apply an IAM policy** to a user, group or role, for example a policy that denies launching new EC2 instances.
- **Apply a service control policy (SCP)** to an account or organizational unit. This works from the management account only.
- **Stop specific EC2 or RDS instances** in the same account. The action runs through AWS Systems Manager and accepts up to 100 instance IDs in one Region ([API reference](https://docs.aws.amazon.com/aws-cost-management/latest/APIReference/API_budgets_SsmActionDefinition.html)).

Each action can run **automatically** or **after your manual approval**.

## How to set up an AWS Budgets action

1. **Create an IAM role for AWS Budgets** that lets it apply policies or stop the instances you choose.
2. In **Billing and Cost Management** → **Budgets**, create a cost budget or open an existing one.
3. On the alert threshold step, choose **Add action**.
4. Choose the IAM role, then the action type: IAM policy, SCP, or automate instances to stop (EC2 or RDS). Select the targets.
5. Choose whether the action runs automatically or requires approval, add notification recipients, and save.

To undo an action, open the budget's alert details and reverse it. AWS notes that a reversed action is no longer evaluated "for the remaining budgeted period" unless you reset it.

## How much do AWS Budgets actions cost?

"Your first two action-enabled budgets are free (regardless of the number of actions you configure per budget) per month. Afterwards each subsequent action-enabled budget will incur a $0.10 daily cost" ([AWS Budgets pricing](https://aws.amazon.com/aws-cost-management/aws-budgets/pricing/)).

## Limits of AWS Budgets actions

- **They're hours late.** "AWS Budgets information is updated up to three times a day," typically 8 to 12 hours apart. A runaway can spend heavily before an action runs.
- **They don't find the offender.** Instance actions stop the instances you selected when you created the action, not whatever is spending right now. Lambda, NAT gateways and new instances aren't covered.
- **Auto Scaling undoes them.** AWS warns that if an action stops an EC2 instance in an Auto Scaling group, "Amazon EC2 Auto Scaling restarts the instance, or launches new instances" ([best practices](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-best-practices.html)).
- **No cross-account instance targeting.** You can't target instances in another account; use an SCP for that.

## Budgets actions vs SpendFuse

| | AWS Budgets actions | SpendFuse |
|---|---|---|
| Signal | Billing data, up to 3 updates a day | Usage metrics every 5 minutes, plus Cost Explorer |
| Trigger | Budget threshold (actual or forecast) | $/hour velocity cap, sudden acceleration, monthly cap |
| What it stops | Instances you listed in advance, or a policy | The offending tagged resource, discovered at trip time |
| Lambda | Only by policy | Reserved concurrency set to 0 (throttled, not deleted) |
| Auto Scaling | Instances get relaunched | Scales the group to 0, then restores its old sizes |
| Undo | Reverse the action | `spendfuse restore` puts back the exact prior state |

Use both. Budgets actions are a sound policy backstop at your monthly limit; SpendFuse is the fast layer that stops a runaway in the first hour. See [how to set a hard spending limit on AWS](aws-hard-spending-limit.md).

## AWS Budgets actions FAQ

### Can AWS Budgets automatically stop EC2 instances?

Yes. A budget action can stop specific EC2 or RDS instances in the same account when a threshold is crossed, automatically or after approval. It acts on the instances you select when you create the action, using billing data that updates up to three times a day.

### Can AWS Budgets actions stop Lambda functions?

Not directly. Budgets actions can stop EC2 and RDS instances or apply IAM and SCP policies. A policy can deny invoking or creating functions, but it doesn't stop events that are already triggering a function. SpendFuse throttles a runaway Lambda function by setting its reserved concurrency to 0.

<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "FAQPage",
  "mainEntity": [
    {"@type": "Question", "name": "Can AWS Budgets automatically stop EC2 instances?",
     "acceptedAnswer": {"@type": "Answer", "text": "Yes. A budget action can stop specific EC2 or RDS instances in the same account when a threshold is crossed, automatically or after approval. It acts on the instances you select when you create the action, using billing data that updates up to three times a day."}},
    {"@type": "Question", "name": "Can AWS Budgets actions stop Lambda functions?",
     "acceptedAnswer": {"@type": "Answer", "text": "Not directly. Budgets actions can stop EC2 and RDS instances or apply IAM and SCP policies. A policy can deny invoking or creating functions, but it doesn't stop events that are already triggering a function. SpendFuse throttles a runaway Lambda function by setting its reserved concurrency to 0."}}
  ]
}
</script>
