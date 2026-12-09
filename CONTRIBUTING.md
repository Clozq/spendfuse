# Contributing to SpendFuse

Thanks for helping people sleep through the night.

## Setup

```bash
pip install -e ".[dev]"
pytest -q            # everything runs offline: no AWS account needed
spendfuse simulate   # watch the fuse trip
```

## Easiest first contributions

Collectors and price-map entries all follow the same pattern:

- **New collector** (SageMaker, RDS, Bedrock, ECS…): copy `spendfuse/collectors/ec2.py`, change the metric math, register it in `collectors/__init__.py`, and add a test with a fake client in `tests/test_engine_and_io.py`.
- **Price-map entries**: add instance types to `spendfuse/pricemap.py` using on-demand us-east-1 prices.

## Docs changes

The docs site lives in `docs/` (MkDocs Material). Preview it with `pip install "mkdocs==1.6.1" "mkdocs-material==9.7.7" && mkdocs serve`. `tests/test_seo.py` checks every page: front matter with a title and description, a bold direct answer as the first paragraph, no dead links, and the canonical definition sentence kept identical across the README, docs, `llms.txt` and `CITATION.cff`. If you add a page, add it to `mkdocs.yml` and to both copies of `llms.txt`.

## The safety rules (non-negotiable)

Any change touching `spendfuse/responder.py` must keep `tests/test_responder.py` green, and:

1. **Never add a destructive call.** If a new action needs an AWS call, add it to `READ_CALLS` or `MUTATING_CALLS`, then regenerate the policy with `spendfuse iam-policy > deploy/iam-policy.json`. Mirror any new action in `deploy/cloudformation/spendfuse.yaml` too; `tests/test_deploy.py` will tell you if you forgot.
2. Every new action implements `plan()`, `apply()` and `revert()`, and `apply()` calls `_guard()` first.
3. Dry-run must stay the default everywhere, including docs and examples.

PRs that touch the safety model need two maintainer approvals.
