#!/usr/bin/env bash
# Runs `evalflow run` for the GitHub Action and records the outcome for the
# comment + enforcement steps. Always exits 0 so the PR comment still posts;
# the "Enforce EvalFlow result" step decides whether to fail the check.
set -euo pipefail

args=()
if [[ -n "${EVALFLOW_CONFIG:-}" ]]; then
  args+=(--config "$EVALFLOW_CONFIG")
fi
if [[ -n "${EVALFLOW_PR_NUMBER:-}" ]]; then
  args+=(--pr-number "$EVALFLOW_PR_NUMBER")
fi
if [[ -n "${EVALFLOW_COMMIT_SHA:-}" ]]; then
  args+=(--commit-sha "$EVALFLOW_COMMIT_SHA")
fi

set +e
evalflow run "${args[@]}" \
  --comment-out evalflow-comment.md \
  --json-out evalflow-verdict.json \
  --block-on-regression
code=$?
set -e

# 0 = pass, 1 = regression (blocking), 2 = error (service down / bad config).
if [[ "$code" == "1" ]]; then
  echo "verdict=regression" >> "$GITHUB_OUTPUT"
elif [[ "$code" == "2" ]]; then
  echo "verdict=error" >> "$GITHUB_OUTPUT"
else
  echo "verdict=pass" >> "$GITHUB_OUTPUT"
fi
echo "$code" > evalflow-status.txt
echo "EvalFlow exit code: $code"
exit 0
