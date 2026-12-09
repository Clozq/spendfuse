# Security policy

SpendFuse runs with permission to stop resources in your AWS account, so we treat safety bugs as security bugs.

**Please report privately** through GitHub's "Report a vulnerability" (Security tab), not in a public issue. We aim to acknowledge reports within 72 hours.

In scope, with highest priority:

- Any way SpendFuse could act on a resource tagged `spendfuse:protected`, or on one without `spendfuse:stoppable`
- Any path that could delete or terminate a resource or its data
- Any mutating call made in dry-run mode
- The MCP server returning `allow` when the status is missing, stale, or tripped
- IAM policy over-grants
