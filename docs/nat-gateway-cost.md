---
title: Why is my AWS NAT gateway so expensive? How to cut NAT gateway costs
description: NAT gateway pricing explained ($0.045 an hour plus $0.045 per GB in us-east-1), the usual causes of a NAT cost spike, free gateway endpoints for S3 and DynamoDB, and spike alerts.
updated: 2026-12-10
---

# Why is my NAT gateway so expensive?

**An AWS NAT gateway charges for every hour it exists and for every gigabyte it processes: $0.045 per hour and $0.045 per GB in US East (N. Virginia), plus data transfer. Bills spike when large volumes of traffic, often to S3, DynamoDB or container registries, flow through the NAT instead of a free gateway endpoint. SpendFuse watches NAT gateway bytes every 5 minutes and alerts you when the data-processing rate runs away.**

## How NAT gateway pricing works

| Charge | US East (N. Virginia) |
|---|---|
| Per NAT gateway-hour | $0.045 |
| Per GB processed | $0.045 |
| Data transfer | Charged separately, at standard EC2 data transfer rates |

Prices are from the [Amazon VPC pricing page](https://aws.amazon.com/vpc/pricing/) and AWS's price list as of December 2026. One idle NAT gateway costs about $33 a month. Pushing 10 TB through it adds about $460 in processing alone.

## Common causes of a NAT gateway cost spike

These are the patterns we see most often. They aren't an official AWS list.

- **S3 or DynamoDB traffic through the NAT.** Private-subnet workloads reading or writing S3 go through the NAT unless a gateway endpoint exists.
- **Container image pulls.** Nodes pulling large images on every scale-out or restart.
- **Cross-AZ routing.** Resources in one Availability Zone using a NAT gateway in another add cross-AZ data charges.
- **A runaway job.** A retry loop downloading the same large file, or a misconfigured log shipper.

## How to reduce NAT gateway costs

1. **Add gateway endpoints for S3 and DynamoDB.** AWS says "There is no additional charge for using gateway endpoints" ([AWS docs](https://docs.aws.amazon.com/vpc/latest/privatelink/gateway-endpoints.html)). Add them to the route tables of your private subnets. They cover same-Region traffic only.
2. **Use interface endpoints** for other AWS services with heavy traffic, such as ECR. They have their own hourly and per-GB charges, so compare costs.
3. **Keep traffic in the same Availability Zone.** AWS recommends keeping resources in the same AZ as their NAT gateway, or creating a NAT gateway in each AZ ([NAT gateway pricing](https://docs.aws.amazon.com/vpc/latest/userguide/nat-gateway-pricing.html)).
4. **Delete NAT gateways you don't use**, for example in dev environments overnight.
5. **Find the talker.** Enable VPC Flow Logs on the NAT gateway's network interface to see which hosts and destinations generate the bytes.

## How to catch a NAT gateway spike early

Billing data updates up to three times a day, so a NAT spike can run for hours before an AWS Budgets alert fires. SpendFuse is an open-source AWS spending kill switch that reads each NAT gateway's `BytesOutToDestination` and `BytesInFromDestination` metrics every 5 minutes, converts them to $/hour, and alerts when the rate passes your cap or suddenly accelerates. A NAT gateway can't be paused, so if the fuse escalates, SpendFuse falls back to throttling or stopping the resources you've tagged `spendfuse:stoppable`.

## NAT gateway FAQ

### How much does an AWS NAT gateway cost per month?

In US East (N. Virginia), a NAT gateway costs $0.045 per hour, about $33 a month, plus $0.045 per GB of data processed and standard data transfer charges.

### Do S3 gateway endpoints cost money?

No. AWS charges nothing extra for gateway endpoints, which are available for S3 and DynamoDB. Routing same-Region S3 and DynamoDB traffic through a gateway endpoint instead of a NAT gateway avoids the NAT per-GB processing charge.

<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "FAQPage",
  "mainEntity": [
    {"@type": "Question", "name": "How much does an AWS NAT gateway cost per month?",
     "acceptedAnswer": {"@type": "Answer", "text": "In US East (N. Virginia), a NAT gateway costs $0.045 per hour, about $33 a month, plus $0.045 per GB of data processed and standard data transfer charges."}},
    {"@type": "Question", "name": "Do S3 gateway endpoints cost money?",
     "acceptedAnswer": {"@type": "Answer", "text": "No. AWS charges nothing extra for gateway endpoints, which are available for S3 and DynamoDB. Routing same-Region S3 and DynamoDB traffic through a gateway endpoint instead of a NAT gateway avoids the NAT per-GB processing charge."}}
  ]
}
</script>
