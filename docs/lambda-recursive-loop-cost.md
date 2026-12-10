---
title: Lambda infinite loop — how to stop it now and prevent a huge AWS bill
description: Stop a runaway or recursive AWS Lambda loop in seconds with reserved concurrency 0, what Lambda's built-in loop detection covers and misses, and how to cap Lambda spend automatically.
updated: 2026-12-10
---

# Lambda infinite loop: stop it and prevent the bill

**To stop a runaway AWS Lambda function immediately, set its reserved concurrency to 0: `aws lambda put-function-concurrency --function-name NAME --reserved-concurrent-executions 0`. That throttles every invocation without deleting anything. Lambda's built-in recursive loop detection stops some loops after about 16 recursive calls, but not loops through services such as DynamoDB. SpendFuse automates the throttle: it detects a Lambda cost spike from usage metrics within minutes and sets reserved concurrency to 0 for you.**

## Stop a runaway Lambda function now

```bash
aws lambda put-function-concurrency \
  --function-name my-function \
  --reserved-concurrent-executions 0
```

AWS documents this as the way to intentionally throttle a function: it "stops your Event Function from processing any events until you remove the limit" ([AWS docs](https://docs.aws.amazon.com/lambda/latest/dg/configuration-concurrency.html)). Reserved concurrency costs nothing. To undo it:

```bash
aws lambda delete-function-concurrency --function-name my-function
```

Then fix the cause before you remove the throttle. Events that were throttled may be retried by the source, for example an SQS queue, so check the queue depth too.

## How much can a Lambda loop cost?

Lambda bills per request and per GB-second of compute. In US East (N. Virginia) on x86, that's $0.20 per million requests and $0.0000166667 per GB-second ([Lambda pricing](https://aws.amazon.com/lambda/pricing/)). By default an account can run up to 1,000 concurrent executions per Region.

A rough worst case for a loop that saturates the default limit:

| | Value |
|---|---|
| Concurrency | 1,000 executions running at all times |
| Memory | 1 GB |
| Compute per hour | 1,000 × 3,600 s × 1 GB = 3.6 million GB-s |
| Compute cost per hour | about **$60** |
| Per day | about **$1,440**, before request charges and downstream services |

Downstream costs (S3 requests, DynamoDB writes, CloudWatch Logs, NAT data) often exceed the Lambda charge itself.

## Does AWS stop recursive Lambda loops automatically?

**Partly.** Lambda recursive loop detection is on by default and free. When a function is invoked more than about 16 times by the same chain of events, Lambda stops the next invocation. It covers loops between Lambda, Amazon SQS, Amazon SNS and Amazon S3 ([AWS docs](https://docs.aws.amazon.com/lambda/latest/dg/invocation-recursion.html)).

It doesn't catch:

- **Loops through other services.** AWS says that when a service such as Amazon DynamoDB forms part of the loop, Lambda can't currently detect and stop it.
- **Functions on older SDKs.** Detection needs a supported AWS SDK version.
- **Runaways that aren't recursion**: a retry storm, a misconfigured schedule, a sudden traffic spike, or a bug that makes every invocation 10x slower.

## How to prevent a Lambda bill spike

1. **Set reserved concurrency** on functions that don't need to scale far. It caps the blast radius permanently.
2. **Write to a different bucket or table** than the one that triggers the function.
3. **Add a dead-letter queue** and a sensible `maxReceiveCount` so poison messages stop retrying.
4. **Create a free AWS Budgets alert**, keeping in mind it fires hours after the spike begins. See [AWS billing alerts](aws-billing-alert.md).
5. **Add an automatic kill switch.** SpendFuse is an open-source AWS spending kill switch. Every 5 minutes it estimates Lambda $/hour from invocations and duration, and when spend runs away it sets the offending function's reserved concurrency to 0. `spendfuse restore` puts the previous setting back.

```bash
pip install git+https://github.com/Clozq/spendfuse
spendfuse simulate   # watch it catch a simulated Lambda retry loop, no AWS account needed
```

## Lambda loop FAQ

### How do I stop a Lambda function from running?

Set its reserved concurrency to 0 with aws lambda put-function-concurrency --function-name NAME --reserved-concurrent-executions 0. This throttles all invocations without deleting the function. Remove the limit with aws lambda delete-function-concurrency when the cause is fixed.

### Does Lambda recursive loop detection catch every loop?

No. It stops loops between Lambda, SQS, SNS and S3 after about 16 recursive invocations, but not loops that pass through other services such as DynamoDB, and it needs a supported AWS SDK version. It also doesn't catch retry storms or traffic spikes.

<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "FAQPage",
  "mainEntity": [
    {"@type": "Question", "name": "How do I stop a Lambda function from running?",
     "acceptedAnswer": {"@type": "Answer", "text": "Set its reserved concurrency to 0 with aws lambda put-function-concurrency --function-name NAME --reserved-concurrent-executions 0. This throttles all invocations without deleting the function. Remove the limit with aws lambda delete-function-concurrency when the cause is fixed."}},
    {"@type": "Question", "name": "Does Lambda recursive loop detection catch every loop?",
     "acceptedAnswer": {"@type": "Answer", "text": "No. It stops loops between Lambda, SQS, SNS and S3 after about 16 recursive invocations, but not loops that pass through other services such as DynamoDB, and it needs a supported AWS SDK version. It also doesn't catch retry storms or traffic spikes."}}
  ]
}
</script>
