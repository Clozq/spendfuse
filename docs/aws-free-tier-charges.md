---
title: Why am I being charged on the AWS Free Tier? How to avoid surprise charges
description: How the credit-based AWS Free Tier works, free plan vs paid plan, the most common reasons free-tier users get charged, and how to stop and prevent the charges.
updated: 2026-12-10
---

# Why am I being charged on the AWS Free Tier?

**On today's AWS Free Tier, a Free plan account can't be charged; AWS says the Free plan "ensures you won't incur any charges." Charges come from a Paid plan account: usage beyond your Free Tier credits, resources outside the Always Free limits, or something left running after you finished. Find the service on the Bills page, stop or delete it, and add a free AWS Budgets alert. SpendFuse adds an automatic kill switch for Paid plan accounts.**

## How the AWS Free Tier works now

New AWS accounts choose a **Free plan** or a **Paid plan** ([AWS Free Tier docs](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html)):

| | Free plan | Paid plan |
|---|---|---|
| Credits | $100 at sign-up, plus up to $100 more for completing activities | Same |
| Can you be charged? | No: "The Free account plan ensures you won't incur any charges" | Yes, standard pay-as-you-go rates once credits are used |
| When it ends | After six months or when credits run out, whichever comes first; the account then closes, and AWS keeps your content for 90 days | Doesn't close when credits run out |
| Always Free offers | Yes | Yes |

Some actions upgrade a Free plan to a Paid plan automatically, for example joining AWS Organizations or setting up an AWS Control Tower landing zone. If your account predates the credit-based Free Tier, check the **Free Tier** page in the Billing and Cost Management console for the terms that apply to you.

## Common reasons free-tier users get charged

- **You're on the Paid plan and your credits ran out.** Usage is then billed at standard rates.
- **Something kept running.** An EC2 instance, an RDS database, a NAT gateway or a load balancer left on after a tutorial keeps billing every hour.
- **Storage stayed behind.** EBS volumes, snapshots and Elastic IP addresses can keep billing after you stop or terminate an instance.
- **You exceeded an Always Free limit.** For example, Lambda's free tier includes one million requests and 400,000 GB-seconds a month.
- **You used another Region.** Resources in a Region you forgot about still bill.

## How to stop the charges

1. Open **Billing and Cost Management** → **Bills** and expand **Charges by service** to see which service and Region is charging.
2. Stop or delete those resources in **every Region**.
3. If you believe the charges were a genuine mistake, open a free **Account and billing** support case. See [unexpected AWS bill](unexpected-aws-bill.md).

## How to avoid surprise charges

- **Stay on the Free plan** while you're learning, if it fits what you're doing.
- **Create a free AWS Budgets alert** at a low amount, such as $1, on a Paid plan account. See [AWS billing alerts](aws-billing-alert.md).
- **Clean up after every tutorial**, including storage and IP addresses.
- **Add an automatic kill switch on Paid plan accounts.** SpendFuse is an open-source AWS spending kill switch that estimates $/hour from usage metrics every 5 minutes and throttles or stops a runaway resource long before the monthly bill. It starts in dry-run mode and never deletes anything.

## AWS Free Tier FAQ

### Can I be charged on the AWS Free plan?

AWS says the Free plan ensures you won't incur any charges. When the Free plan ends, after six months or when credits run out, the account closes unless you upgrade to a Paid plan. Charges apply on the Paid plan once Free Tier credits are used up.

### Why was I charged when I'm still in the free tier?

Usually because the account is on the Paid plan and usage went beyond the credits or Always Free limits, or because resources such as EC2 instances, EBS volumes, NAT gateways or Elastic IP addresses kept running. Check the Bills page by service and Region.

<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "FAQPage",
  "mainEntity": [
    {"@type": "Question", "name": "Can I be charged on the AWS Free plan?",
     "acceptedAnswer": {"@type": "Answer", "text": "AWS says the Free plan ensures you won't incur any charges. When the Free plan ends, after six months or when credits run out, the account closes unless you upgrade to a Paid plan. Charges apply on the Paid plan once Free Tier credits are used up."}},
    {"@type": "Question", "name": "Why was I charged when I'm still in the free tier?",
     "acceptedAnswer": {"@type": "Answer", "text": "Usually because the account is on the Paid plan and usage went beyond the credits or Always Free limits, or because resources such as EC2 instances, EBS volumes, NAT gateways or Elastic IP addresses kept running. Check the Bills page by service and Region."}}
  ]
}
</script>
