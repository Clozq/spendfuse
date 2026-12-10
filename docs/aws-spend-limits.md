---
title: AWS Spend Limits explained — how the hard cap works and what it doesn't cover
description: AWS Spend Limits caps monthly spend per project and pauses it at the limit. How it works, the 10-project and $20 rules, what happens at the cap, and where SpendFuse fits.
updated: 2026-12-10
---

# AWS Spend Limits explained

**AWS Spend Limits is a hard monthly cap that AWS launched in September 2026: when a project reaches its limit, AWS pauses the project and stops all of its resources. It applies per project in the new AWS experience, needs a Paid Plan, covers up to 10 projects, and AWS designed it for experimentation, learning and sandbox workloads. For accounts and workloads it doesn't cover, SpendFuse is an open-source alternative that caps spend by throttling or stopping only the runaway resource.**

Everything below is from AWS's [spend limits documentation](https://docs.aws.amazon.com/accounts/latest/reference/create-spend-limit.html) as of December 2026. AWS changes features often, so check the docs before you rely on a detail.

## What is AWS Spend Limits?

AWS Spend Limits is a hard spending cap on an AWS project. Unlike an AWS Budgets alert, which only notifies you, a spend limit acts: when actual costs reach the limit, AWS "pauses your project and stops all resources." AWS says a spend limit "is a type of AWS Budgets."

## How do AWS Spend Limits work?

1. **You set a monthly limit on a project.** The limit "will take effect immediately" after you save it.
2. **AWS warns you as spend grows.** You get email and in-console notifications at 50%, 75% and 90% of the limit, plus a notification when you're on track to reach it in the next 10 days. Text alerts at 90% are available to a verified US mobile number.
3. **Optional early controls act before the cap.** About 7 days before you'd reach the limit, new resources stop launching. About 5 days before, idle EC2, RDS and SageMaker resources are paused. About 4 days before, your highest-cost active resources are paused.
4. **At the limit, the project pauses.** All resources stop; your data is preserved.
5. **To resume, raise the limit.** AWS notes that "some resources may need to be manually restarted." If you take no action within 90 days of the pause, AWS permanently deletes the project's data.

## AWS Spend Limits requirements and limits

| Rule | Value |
|---|---|
| Scope | Per project, in the new AWS experience |
| Plan | Paid Plan required |
| Projects with a limit | Up to 10 |
| Minimum limit | $20, or a conservative estimate of your likely spend, whichever is greater |
| What counts | Pre-tax charges; credits are excluded |
| Who can manage it | Project owners (anyone with project access can view it) |
| At the cap | Project paused, all resources stopped, data kept for 90 days |

## What AWS Spend Limits doesn't cover

- **Accounts outside the new AWS experience.** Spend limits are a project feature. If your workloads run in an existing AWS account or an AWS Organizations member account, check whether the feature is available to you.
- **Production workloads.** Pausing a whole project stops everything in it, including healthy services. AWS positions the feature for experimentation, learning and sandbox use.
- **Partial responses.** A spend limit pauses the whole project rather than stopping only the resource that's running away.
- **More than 10 projects.**
- **AI-agent pre-checks.** There's no way for an agent to ask "can I afford this?" before it provisions something.

## AWS Spend Limits vs SpendFuse

| | AWS Spend Limits | SpendFuse |
|---|---|---|
| Where it works | Projects in the new AWS experience, Paid Plan | **Any AWS account**, including production and Organizations member accounts |
| What triggers it | Actual cost reaching a monthly limit, plus optional forecast-based early pauses | **Estimated $/hour** from usage metrics every 5 minutes, sudden **acceleration**, and a monthly cap |
| What it stops | The whole project | **Only the offending tagged resource first**, widening only if spend continues |
| Protected resources | — | `spendfuse:protected` resources are never touched |
| Undo | Raise the limit, restart some resources by hand | `spendfuse restore` puts back the exact prior state |
| AI agents | — | MCP `check_budget` lets an agent check the budget before spending |
| Cost | Included with the Paid Plan | Open source (Apache-2.0); a few dollars a month to run in your account |

**Use both where you can.** Put a spend limit on sandbox projects as an absolute ceiling, and run SpendFuse where pausing everything isn't acceptable, or where a runaway can do damage in hours, well before a monthly cap is reached. See [how to set a hard spending limit on AWS](aws-hard-spending-limit.md) and the [full comparison](comparison.md).

## AWS Spend Limits FAQ

### Is AWS Spend Limits free?

Spend limits require a Paid Plan. AWS's documentation doesn't list a separate charge for the feature itself.

### What is the minimum AWS spend limit?

The minimum is the greater of $20 or a conservative estimate of your likely spend. If your previous month's spend was high, that becomes the minimum.

### Does AWS delete my data when a spend limit is reached?

No, not immediately. AWS pauses the project and preserves your data. If you take no action within 90 days of the pause, AWS permanently deletes the project data.

### Can I set an AWS spend limit on my whole account?

AWS documents spend limits at the project level: some projects can have a limit and others not, up to 10 projects. For account-wide protection on any account, combine AWS Budgets with an automated response such as SpendFuse.

<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "FAQPage",
  "mainEntity": [
    {"@type": "Question", "name": "Is AWS Spend Limits free?",
     "acceptedAnswer": {"@type": "Answer", "text": "Spend limits require a Paid Plan. AWS's documentation doesn't list a separate charge for the feature itself."}},
    {"@type": "Question", "name": "What is the minimum AWS spend limit?",
     "acceptedAnswer": {"@type": "Answer", "text": "The minimum is the greater of $20 or a conservative estimate of your likely spend. If your previous month's spend was high, that becomes the minimum."}},
    {"@type": "Question", "name": "Does AWS delete my data when a spend limit is reached?",
     "acceptedAnswer": {"@type": "Answer", "text": "No, not immediately. AWS pauses the project and preserves your data. If you take no action within 90 days of the pause, AWS permanently deletes the project data."}},
    {"@type": "Question", "name": "Can I set an AWS spend limit on my whole account?",
     "acceptedAnswer": {"@type": "Answer", "text": "AWS documents spend limits at the project level: some projects can have a limit and others not, up to 10 projects. For account-wide protection on any account, combine AWS Budgets with an automated response such as SpendFuse."}}
  ]
}
</script>
