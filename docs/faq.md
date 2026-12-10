---
title: SpendFuse FAQ — AWS spending limits, runaway bills and AI agents
description: Answers about SpendFuse, the open-source AWS kill switch. Does AWS have a spending cap, will SpendFuse delete anything, how fast it detects a runaway, cost, coverage.
updated: 2026-12-10
---

# SpendFuse FAQ

**SpendFuse stops runaway AWS bills within minutes, never deletes anything, and costs a few dollars a month or less to run.** Short answers to the most common questions follow.

## What is SpendFuse?

SpendFuse is an open-source AWS spending kill switch. It detects runaway cloud spend within minutes from usage metrics and automatically throttles or stops the resource causing it. It runs as one Lambda function in your own AWS account, starts in dry-run mode, and is licensed under Apache-2.0.

## Does AWS have a hard spending limit?

Not for most accounts. AWS Budgets sends alerts and can run actions, but it uses billing data that updates a few times a day. AWS Spend Limits, launched in September 2026, caps monthly spend per project (up to 10 projects, Paid Plan only) and stops all of a project's resources at the cap; AWS designed it for experimentation and sandbox workloads. SpendFuse adds a minutes-fast cap to any account.

## Will SpendFuse delete my resources or data?

No. SpendFuse never deletes or terminates anything. Its code refuses destructive AWS calls, and its IAM policy doesn't grant them. It only throttles and stops resources tagged `spendfuse:stoppable`, records their prior state, and `spendfuse restore` undoes every action.

## How fast does SpendFuse detect a runaway?

In the bundled simulation, SpendFuse trips 25 minutes after a Lambda loop starts compounding, and within 55 minutes on a slow ramp that grows 15% every 5 minutes. Real-world detection also depends on CloudWatch metric delivery, which typically adds a few minutes.

## How much does SpendFuse cost to run?

Usually a few dollars a month or less. SpendFuse is one Lambda function running every 5 minutes, a pay-per-request DynamoDB table, CloudWatch metric reads, and a Cost Explorer query every 6 hours. At $0.01 per request, those queries cost about $1.20 a month.

## Which AWS services does SpendFuse cover?

SpendFuse 0.1 measures Lambda, EC2 and NAT gateway spend directly. It can throttle Lambda functions and Auto Scaling groups and stop EC2 instances. Its Cost Explorer monthly check covers every service. Collectors for SageMaker, RDS and Bedrock are on the roadmap.

## Can SpendFuse stop an AI agent from overspending?

Yes. An AI agent can call SpendFuse's MCP tool `check_budget` before provisioning; it fails closed, so it denies whenever the budget can't be confirmed healthy. If the agent overspends anyway, SpendFuse throttles or stops the resources. With opt-in break-glass, it deactivates the agent's IAM access key.

## What happens if SpendFuse itself breaks?

SpendFuse deploys CloudWatch alarms that notify you if its function errors, stops running for 15 minutes, or runs with partial visibility. One failing collector or notification channel doesn't stop the others.

## Does SpendFuse work with GCP or Azure?

Not yet. SpendFuse 0.1 supports AWS only. GCP and Azure adapters are on the roadmap.

## Is SpendFuse a replacement for AWS Budgets?

No. SpendFuse complements AWS Budgets. Keep Budgets as the billing-accurate alert and backstop; SpendFuse is the fast-acting layer that responds within minutes. See [the comparison](comparison.md).

<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "FAQPage",
  "mainEntity": [
    {"@type": "Question", "name": "Does AWS have a hard spending limit?",
     "acceptedAnswer": {"@type": "Answer", "text": "Not for most accounts. AWS Budgets sends alerts and can run actions, but it uses billing data that updates a few times a day. AWS Spend Limits, launched in September 2026, caps monthly spend per project (up to 10 projects, Paid Plan only) and stops all of a project's resources at the cap; AWS designed it for experimentation and sandbox workloads. SpendFuse adds a minutes-fast cap to any account."}},
    {"@type": "Question", "name": "Will SpendFuse delete my resources or data?",
     "acceptedAnswer": {"@type": "Answer", "text": "No. SpendFuse never deletes or terminates anything. Its code refuses destructive AWS calls, and its IAM policy doesn't grant them. It only throttles and stops resources tagged spendfuse:stoppable, records their prior state, and spendfuse restore undoes every action."}},
    {"@type": "Question", "name": "Can SpendFuse stop an AI agent from overspending?",
     "acceptedAnswer": {"@type": "Answer", "text": "Yes. An AI agent can call SpendFuse's MCP tool check_budget before provisioning; it fails closed, so it denies whenever the budget can't be confirmed healthy. If the agent overspends anyway, SpendFuse throttles or stops the resources. With opt-in break-glass, it deactivates the agent's IAM access key."}}
  ]
}
</script>
