#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1:8788}"

pass=0
fail=0

log() { printf '%s\n' "$*"; }

run_test() {
  local name="$1"
  shift
  if "$@"; then
    log "[PASS] $name"
    pass=$((pass+1))
  else
    log "[FAIL] $name"
    fail=$((fail+1))
  fi
}

http_status() {
  local method="$1"
  local path="$2"
  local body="${3:-}"
  if [[ -n "$body" ]]; then
    curl -sS -o /tmp/api-test-body.$$ -w "%{http_code}" -X "$method" \
      -H 'Content-Type: application/json' \
      -d "$body" \
      "$BASE_URL$path"
  else
    curl -sS -o /tmp/api-test-body.$$ -w "%{http_code}" -X "$method" \
      "$BASE_URL$path"
  fi
}

assert_status_200() {
  local method="$1" path="$2" body="${3:-}"
  local code
  code="$(http_status "$method" "$path" "$body")"
  [[ "$code" == "200" ]]
}

assert_json_contains() {
  local needle="$1"
  grep -q "$needle" /tmp/api-test-body.$$
}

# 1) GET /api/issues
run_test "GET /api/issues returns 200" assert_status_200 GET /api/issues
run_test "GET /api/issues response has ok field" assert_json_contains '"ok"'

# 2) POST /api/issues
ISSUE_TITLE="P0 API Test $(date +%s)"
ISSUE_BODY='{"title":"'"$ISSUE_TITLE"'","description":"This is API test payload with enough length.","linkedORs":["OR-TEST-1"]}'
run_test "POST /api/issues returns 200" assert_status_200 POST /api/issues "$ISSUE_BODY"
run_test "POST /api/issues response has issueId" assert_json_contains '"issueId"'
run_test "POST /api/issues response echoes title" assert_json_contains "$ISSUE_TITLE"

# 3) GET /api/features
run_test "GET /api/features returns 200" assert_status_200 GET /api/features

# 4) GET /api/ors
run_test "GET /api/ors returns 200" assert_status_200 GET /api/ors

log "---"
log "TOTAL: $((pass+fail)), PASS: $pass, FAIL: $fail"

if [[ $fail -gt 0 ]]; then
  exit 1
fi
