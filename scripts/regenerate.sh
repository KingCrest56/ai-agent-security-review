#!/usr/bin/env bash
# Rebuild the published decision records and check catalogue from the current code.
# Run from the repository root after `pip install -e ".[dev]"`.
set -euo pipefail
agentreview review --as-of 2026-12-08 --out reviews > /dev/null
agentreview checks > CHECKS.md
agentreview eval > eval/scorecard.md
agentreview faults > eval/faults.md
agentreview simulate --out docs/simulation.md > /dev/null
echo "Regenerated reviews/, CHECKS.md, eval/ scorecards and docs/simulation.md"
