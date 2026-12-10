---
title: Unexpected AWS bill? What to do now, and how to ask AWS for a refund
description: Got a surprise AWS bill? Find what's charging you, stop it in every Region, open a free billing support case to request an adjustment, and stop it happening again.
updated: 2026-12-10
---

# Unexpected AWS bill: what to do now

**If you get an unexpected AWS bill, first stop the charges: find the service and Region on the Bills page, then stop or delete the resources causing them. Next, open a free "Account and billing" case in AWS Support Center to explain what happened and ask for a review. Finally, add protection so it can't happen again: a free AWS Budgets alert, plus an automatic kill switch such as SpendFuse.**

## 1. Find what's charging you

1. Open **Billing and Cost Management** → **Bills**, select the month, and expand **Charges by service**. Each service breaks down by Region.
2. Open **Cost Explorer**, group by **Service**, then by **Region** or **Usage type**, with daily granularity. This shows when the spend started.
3. Look at **every Region**, not just your usual one. Resources you forgot about, or that someone else launched, often sit in a Region you never open.

AWS keeps a checklist of common causes in [Understanding unexpected charges](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/checklistforunwantedcharges.html).

## 2. Stop the charges

Stopping a service isn't always enough; some charges continue until the resource is deleted. Common culprits:

| What you see on the bill | Typical cause | What to do |
|---|---|---|
| EC2 instances | A forgotten or oversized instance, often a GPU | Stop it, or terminate it if you don't need it |
| EBS volumes and snapshots | Storage left behind after instances were terminated | Delete volumes and snapshots you don't need (storage is billed even when the instance is stopped) |
| NAT gateway | Hourly charge plus data processed | Delete unused NAT gateways; see [NAT gateway costs](nat-gateway-cost.md) |
| Lambda | A retry or recursive loop | Set reserved concurrency to 0; see [Lambda loops](lambda-recursive-loop-cost.md) |
| Elastic IPs, load balancers, RDS | Left running after a test | Release or delete them |
| Charges on a new account | Paid plan usage beyond Free Tier credits | See [AWS Free Tier charges](aws-free-tier-charges.md) |
| Many Regions, unfamiliar instances | Leaked access keys | Follow [leaked AWS access keys](leaked-aws-access-keys.md) right away |

If spend is still climbing while you investigate, the emergency steps in [how to stop a runaway AWS bill](stop-runaway-aws-bill.md) stop it in minutes.

## 3. Ask AWS for a billing adjustment

AWS says: "All AWS account owners have access to account and billing support free of charge" ([AWS docs](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/billing-get-answers.html)). You don't need a paid support plan.

1. Sign in as the root user or an IAM user with permission to open support cases.
2. Open **Support Center** → **Create case** → **Account and billing support**.
3. Explain, factually: which charges, what caused them, and what you've already done to stop them and prevent a repeat.
4. Choose **Web** or **Phone** as the contact method. Instant messaging isn't available for billing inquiries.

**Be realistic.** AWS reviews these requests case by case and doesn't promise a refund. People commonly report better outcomes when the cause was a genuine mistake and they've already cleaned up and added protection, so do steps 2 and 4 before you write the case.

## 4. Make sure it doesn't happen again

- **Create a free AWS Budgets alert** today. See [how to set up an AWS billing alert](aws-billing-alert.md).
- **Know the alert delay.** AWS billing data updates up to three times a day, so alerts arrive hours after a spike starts.
- **Add an automatic response.** SpendFuse is an open-source AWS spending kill switch. It estimates $/hour from usage metrics every 5 minutes and throttles or stops the runaway resource, never deleting anything. [Try the offline demo](index.md#quickstart) in one minute.

## Unexpected AWS bill FAQ

### Will AWS refund an unexpected bill?

Sometimes. Billing support is free, and AWS reviews adjustment requests case by case without guaranteeing an outcome. Open an Account and billing case, explain the cause factually, and show that you've stopped the charges and added protection.

### Why is AWS still charging me after I stopped my instance?

A stopped EC2 instance stops compute charges, but attached EBS volumes, snapshots, Elastic IP addresses and other resources keep billing until you delete them. Check the Bills page by service and Region to find what's still charging.

### How do I see which AWS service is costing me money?

Open the Bills page in the Billing and Cost Management console and expand Charges by service, or use Cost Explorer grouped by Service and Region with daily granularity to see when the spend started.

<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "FAQPage",
  "mainEntity": [
    {"@type": "Question", "name": "Will AWS refund an unexpected bill?",
     "acceptedAnswer": {"@type": "Answer", "text": "Sometimes. Billing support is free, and AWS reviews adjustment requests case by case without guaranteeing an outcome. Open an Account and billing case, explain the cause factually, and show that you've stopped the charges and added protection."}},
    {"@type": "Question", "name": "Why is AWS still charging me after I stopped my instance?",
     "acceptedAnswer": {"@type": "Answer", "text": "A stopped EC2 instance stops compute charges, but attached EBS volumes, snapshots, Elastic IP addresses and other resources keep billing until you delete them. Check the Bills page by service and Region to find what's still charging."}},
    {"@type": "Question", "name": "How do I see which AWS service is costing me money?",
     "acceptedAnswer": {"@type": "Answer", "text": "Open the Bills page in the Billing and Cost Management console and expand Charges by service, or use Cost Explorer grouped by Service and Region with daily granularity to see when the spend started."}}
  ]
}
</script>
