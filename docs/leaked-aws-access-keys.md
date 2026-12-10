---
title: Leaked AWS access keys — what to do right now to stop the charges
description: AWS access key leaked or account compromised? Deactivate the key, check CloudTrail, clean up every Region, open a free support case, and limit what a leaked key can spend.
updated: 2026-12-10
---

# Leaked AWS access keys: what to do right now

**If an AWS access key leaks, deactivate it immediately in IAM, then check CloudTrail and every AWS Region for resources you didn't create (often EC2 or GPU instances used for crypto mining), remove them, and open a support case from the affected account saying you have an urgent security incident. To limit the damage from the next leak, use short-lived credentials and add an automatic kill switch such as SpendFuse, which can stop runaway compute and, if you opt in, deactivate access keys.**

## Do this first: deactivate the key

1. In the **IAM console**, find the user that owns the key and open **Security credentials**.
2. Choose **Actions** → **Deactivate** on the leaked access key. Deactivating is instant and reversible; delete it once you've confirmed nothing legitimate depends on it.
3. If the key belonged to the **root user**, delete it. AWS recommends never creating root access keys.
4. Rotate any other credentials that could have been exposed in the same place, such as a public repository, a CI log or a shared `.env` file.

Removing the key from a public GitHub repository isn't enough. Assume it was copied within minutes.

## Find and remove what the attacker created

AWS's guidance for exposed keys says to check for unauthorized usage and to "pay special attention to running Amazon EC2 instances, Spot Instance requests, access keys, and IAM users" ([AWS Trusted Advisor docs](https://docs.aws.amazon.com/awssupport/latest/user/security-checks.html)). AWS's incident playbook adds: "Check all AWS regions, even regions where you do not launch AWS resources in" ([AWS customer playbook](https://github.com/aws-samples/aws-customer-playbook-framework/blob/main/docs/Compromised_IAM_Credentials.md)).

- **CloudTrail → Event history:** filter by the leaked access key ID to see every API call made with it.
- **Every Region:** look for EC2 instances, Spot requests, Lambda functions and Auto Scaling groups you don't recognize.
- **IAM:** look for new users, access keys, roles or policies the attacker created to keep access. Remove them.
- **Billing → Bills:** look for services and Regions you don't use.

If AWS detects the exposed key first, it may attach an AWS managed quarantine policy (the `AWSCompromisedKeyQuarantine` family) to the user and open a support case. Follow the instructions in that case rather than removing the policy.

## Open a support case

Open a case from the affected account and say you have an urgent security incident. AWS's security baseline guidance says the AWS Customer Incident Response Team helps "at no additional charge, regardless of your AWS Support plan" ([AWS prescriptive guidance](https://docs.aws.amazon.com/prescriptive-guidance/latest/aws-startup-security-baseline/security-incident-response-and-resources.html)). Account and billing support is free for every account.

**About the charges:** AWS doesn't publicly guarantee an adjustment for charges caused by unauthorized use. Ask in an Account and billing case after you've cleaned up, and expect AWS to confirm the account is secure first. See [unexpected AWS bill](unexpected-aws-bill.md).

## How to limit what a leaked key can cost

- **Prefer short-lived credentials:** IAM Identity Center for people, IAM roles for workloads, and OIDC for CI instead of long-lived access keys.
- **Scan for secrets** before you commit and in CI.
- **Create a free AWS Budgets alert**, keeping in mind that billing data updates up to three times a day. See [AWS billing alerts](aws-billing-alert.md).
- **Add a fast automatic response.** SpendFuse is an open-source AWS spending kill switch. It estimates $/hour from usage metrics every 5 minutes and stops or throttles runaway resources tagged `spendfuse:stoppable`. Its opt-in break-glass level deactivates specific IAM access keys you list, such as an AI agent's or a CI user's, when spend keeps climbing. Instances an attacker launches won't carry your tags, so SpendFuse's alert is your signal to follow the steps above.

## Leaked AWS keys FAQ

### What should I do if my AWS access key is exposed on GitHub?

Deactivate the key in IAM immediately, then check CloudTrail for activity by that key ID and check every Region for resources you didn't create. Remove them, delete any IAM users or keys the attacker created, and open a support case from the affected account.

### Can attackers run up my AWS bill with a leaked key?

Yes. A leaked key with broad permissions can launch EC2 and GPU instances in every Region, commonly for crypto mining, and charges accrue until the resources are removed. Deactivate the key first, then clean up every Region.

<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "FAQPage",
  "mainEntity": [
    {"@type": "Question", "name": "What should I do if my AWS access key is exposed on GitHub?",
     "acceptedAnswer": {"@type": "Answer", "text": "Deactivate the key in IAM immediately, then check CloudTrail for activity by that key ID and check every Region for resources you didn't create. Remove them, delete any IAM users or keys the attacker created, and open a support case from the affected account."}},
    {"@type": "Question", "name": "Can attackers run up my AWS bill with a leaked key?",
     "acceptedAnswer": {"@type": "Answer", "text": "Yes. A leaked key with broad permissions can launch EC2 and GPU instances in every Region, commonly for crypto mining, and charges accrue until the resources are removed. Deactivate the key first, then clean up every Region."}}
  ]
}
</script>
