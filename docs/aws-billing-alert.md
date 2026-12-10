---
title: How to set up an AWS billing alert (Budgets and CloudWatch billing alarms)
description: Step-by-step AWS billing alert setup with AWS Budgets or a CloudWatch billing alarm, how often each updates, what they cost, and why alerts alone don't stop a runaway bill.
updated: 2026-12-10
---

# How to set up an AWS billing alert

**The fastest way to get an AWS billing alert is to create a cost budget in AWS Budgets with an email threshold; it's free. You can also create a CloudWatch billing alarm on the `EstimatedCharges` metric in US East (N. Virginia). Both rely on billing data that updates a few times a day, so they warn you hours after a spike starts. To stop spending automatically, add a kill switch such as SpendFuse.**

## Option 1: AWS Budgets alert (recommended)

AWS Budgets is the standard way to get billing alerts. AWS says you can "monitor and receive notifications on your budgets free of charge" ([AWS Budgets pricing](https://aws.amazon.com/aws-cost-management/aws-budgets/pricing/)).

1. Open the **Billing and Cost Management** console and choose **Budgets** → **Create budget**.
2. Choose **Use a template** → **Monthly cost budget** for the quickest setup, or **Customize** → **Cost budget** for more control.
3. Enter your monthly budget amount, for example $50.
4. Add email recipients. The monthly template alerts on actual spend and on forecasted spend crossing the budget.
5. Choose **Create budget**.

**Tip:** add a second alert at a low threshold, such as 50% of the budget, so you hear about trouble early in the month.

## Option 2: CloudWatch billing alarm

A CloudWatch billing alarm watches the `EstimatedCharges` metric, which represents your worldwide charges ([AWS docs](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/monitor_estimated_charges_with_cloudwatch.html)).

1. In the Billing and Cost Management console, open **Billing Preferences** → **Alert preferences** → **Edit**, select **Receive CloudWatch Billing Alerts**, and save. Wait about 15 minutes for billing data to appear.
2. Switch the console Region to **US East (N. Virginia)**. Billing metrics exist only in that Region.
3. In CloudWatch, choose **Alarms** → **Create alarm** → **Select metric** → **Billing** → **Total Estimated Charge** → **EstimatedCharges**.
4. Set the statistic to **Maximum** and the period to **6 hours**, as AWS recommends.
5. Set a static threshold, for example "greater than 50 USD", and attach an SNS topic that emails you.

With consolidated billing, the payer (management) account must enable billing alerts. Billing alarms use actual charges only, not forecasts.

## How fast are AWS billing alerts?

**Hours, not minutes.** AWS says "AWS Budgets information is updated up to three times a day," and updates "typically occur 8–12 hours after the previous update" ([AWS docs](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html)). CloudWatch receives estimated charges "several times daily." AWS itself warns that you "might incur additional costs or usage that exceed your budget notification threshold before AWS Budgets can notify you."

That delay is fine for steady spend. It isn't enough for a runaway: a Lambda retry loop spending $50 an hour can run all night before the next billing update.

## Do billing alerts stop AWS charges?

**No.** An alert only notifies you. To act automatically you have three options:

- **AWS Budgets actions** can apply an IAM or SCP policy, or stop specific EC2 and RDS instances, when a threshold is crossed. They act on the same delayed billing data. See [AWS Budgets actions](aws-budgets-actions.md).
- **AWS Spend Limits** pauses a whole project at a monthly cap, for projects in the new AWS experience. See [AWS Spend Limits explained](aws-spend-limits.md).
- **SpendFuse** is an open-source AWS spending kill switch that estimates $/hour from usage metrics every 5 minutes. When spend runs away it throttles or stops the offending resource, and `spendfuse restore` undoes it. See [how to set a hard spending limit on AWS](aws-hard-spending-limit.md).

Keep a Budgets alert on every account either way: it's free and it's the billing-accurate backstop.

## AWS billing alert FAQ

### Are AWS billing alerts free?

Yes. AWS Budgets monitoring and notifications are free. Action-enabled budgets are free for the first two per month, then $0.10 per day each. CloudWatch billing alarms are standard CloudWatch alarms and follow CloudWatch alarm pricing.

### Why can't I find the AWS billing metric in CloudWatch?

Billing metrics live only in US East (N. Virginia), and only after you enable Receive CloudWatch Billing Alerts in Billing Preferences. It takes about 15 minutes for data to appear after you enable it.

### How often does AWS update billing data?

AWS Budgets updates up to three times a day, typically 8 to 12 hours apart. Cost Explorer refreshes cost data at least once every 24 hours. For minute-level visibility you need usage metrics, which is what SpendFuse uses.

<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "FAQPage",
  "mainEntity": [
    {"@type": "Question", "name": "Are AWS billing alerts free?",
     "acceptedAnswer": {"@type": "Answer", "text": "Yes. AWS Budgets monitoring and notifications are free. Action-enabled budgets are free for the first two per month, then $0.10 per day each. CloudWatch billing alarms are standard CloudWatch alarms and follow CloudWatch alarm pricing."}},
    {"@type": "Question", "name": "Why can't I find the AWS billing metric in CloudWatch?",
     "acceptedAnswer": {"@type": "Answer", "text": "Billing metrics live only in US East (N. Virginia), and only after you enable Receive CloudWatch Billing Alerts in Billing Preferences. It takes about 15 minutes for data to appear after you enable it."}},
    {"@type": "Question", "name": "How often does AWS update billing data?",
     "acceptedAnswer": {"@type": "Answer", "text": "AWS Budgets updates up to three times a day, typically 8 to 12 hours apart. Cost Explorer refreshes cost data at least once every 24 hours. For minute-level visibility you need usage metrics, which is what SpendFuse uses."}}
  ]
}
</script>
