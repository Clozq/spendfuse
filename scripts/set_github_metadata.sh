#!/usr/bin/env bash
# Set the GitHub "About" description, homepage and topics for discovery.
# Run once after the repo exists: scripts/set_github_metadata.sh [owner/repo]
# Requires the GitHub CLI (gh), authenticated with admin rights on the repo.
set -euo pipefail

REPO="${1:-Clozq/spendfuse}"
DESCRIPTION="Open-source kill switch for your AWS bill: detects runaway cloud spend in minutes and stops it before the bill arrives. MCP budget check for AI agents."
HOMEPAGE="https://clozq.github.io/spendfuse/"

# GitHub allows at most 20 topics, lowercase with hyphens.
TOPICS=(
  aws aws-billing aws-cost-optimization aws-lambda cost-control cloud-cost
  billing-alerts spending-limit budget kill-switch finops guardrails
  serverless terraform cloudformation mcp mcp-server ai-agents llm-agents devops
)

gh repo edit "$REPO" --description "$DESCRIPTION" --homepage "$HOMEPAGE"
for topic in "${TOPICS[@]}"; do
  gh repo edit "$REPO" --add-topic "$topic"
done
echo "set description, homepage and ${#TOPICS[@]} topics on $REPO"
echo "next: upload a 1280x640 social preview image in Settings -> General -> Social preview"
