#!/usr/bin/env bash
# Local end-to-end smoke: boots the FastAPI service against SQLite, seeds a
# baseline, runs the real `evalflow run` CLI (pass), then injects a regression
# via the API and confirms it blocks. Replaces the compose smoke when Docker's
# daemon is unavailable.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DB="$(cygpath -w "$ROOT/smoke.db")"
DB_URL="sqlite:///${DB//\\//}"
PORT=8123
BASE="http://127.0.0.1:$PORT"

rm -f "$ROOT/smoke.db"
export EVALFLOW_DATABASE_URL="$DB_URL"
export EVALFLOW_SERVICE_BASE_URL="$BASE"
export EVALFLOW_SERVICE_URL="$BASE"

echo "== applying migrations =="
cd "$ROOT"
uv run alembic upgrade head >/dev/null

echo "== booting service on :$PORT =="
uv run uvicorn service.main:app --port "$PORT" --log-level warning &
SRV=$!
trap 'kill $SRV 2>/dev/null || true; sleep 1; rm -f "$ROOT/smoke.db" 2>/dev/null || true' EXIT
for _ in $(seq 1 20); do
  curl -sf "$BASE/healthz" >/dev/null 2>&1 && break
  sleep 1
done
curl -sf "$BASE/healthz" >/dev/null || { echo "service did not start"; exit 1; }
echo "service up"

echo "== seeding baseline (100% pass) =="
curl -sf -X POST "$BASE/baselines" -H 'content-type: application/json' \
  -d '{"suite_id":"evalflow-dogfood","commit_sha":"base","pass_rate":1.0,"p95_latency_ms":100.0,"cost_usd":0.02}' \
  >/dev/null

echo "== running evalflow CLI (all pass -> expect exit 0) =="
set +e
uv run evalflow run --config examples/evalflow.yml \
  --comment-out smoke-comment.md --json-out smoke-verdict.json \
  --block-on-regression
CODE=$?
set -e
echo "CLI exit code: $CODE (expect 0)"
[ "$CODE" -eq 0 ] || { echo "FAIL: expected pass"; exit 1; }
grep -q "no regression" smoke-comment.md && echo "comment: no regression OK"

echo "== injecting regression run via API =="
RUN_ID=$(curl -sf -X POST "$BASE/runs" -H 'content-type: application/json' \
  -d '{"suite_id":"evalflow-dogfood","commit_sha":"abc","pr_number":99,"wall_time_ms":500,
       "cases":[
         {"case_id":"a","passed":false,"latency_ms":100.0,"cost_usd":0.01},
         {"case_id":"b","passed":false,"latency_ms":100.0,"cost_usd":0.01},
         {"case_id":"c","passed":true,"latency_ms":100.0,"cost_usd":0.01}]}' \
  | uv run python -c "import sys,json; print(json.load(sys.stdin)['id'])")
VERDICT=$(curl -sf -X POST "$BASE/evaluate" -H 'content-type: application/json' \
  -d "{\"run_id\":$RUN_ID}" \
  | uv run python -c "import sys,json; print(json.load(sys.stdin)['verdict'])")
echo "evaluated verdict: $VERDICT (expect regression)"
[ "$VERDICT" = "regression" ] || { echo "FAIL: expected regression"; exit 1; }

echo "== metrics =="
curl -sf "$BASE/metrics" | grep -q "evalflow_runs_total" && echo "metrics OK"

rm -f smoke-comment.md smoke-verdict.json
echo "SMOKE PASSED"
