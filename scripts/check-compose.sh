#!/usr/bin/env bash
# Smoke test for the local Docker Compose stack (compose.yaml).
#
# Starts the stack under a separate project name, so your own dev data
# (project "travelapp") is never touched, checks every service, then removes
# the test containers and volumes again.
#
# Usage (from the repository root):
#   cp .env.example .env        # once
#   scripts/check-compose.sh
#   ENV_FILE=.env.example scripts/check-compose.sh   # e.g. in CI, without a .env
#
# Needs: bash, docker (with compose v2), curl 7.75+ (for --aws-sigv4). Stop your dev stack first
# (`docker compose down`), because both use the same localhost ports.
set -euo pipefail

cd "$(dirname "$0")/.."

PROJECT="travelapp-check"
ENV_FILE="${ENV_FILE:-.env}"
compose() { docker compose -p "$PROJECT" --env-file "$ENV_FILE" "$@"; }

failures=0
pass() { printf '  PASS  %s\n' "$1"; }
fail() { printf '  FAIL  %s\n' "$1"; failures=$((failures + 1)); }
check() { # check "description" command...
  local desc="$1"; shift
  if "$@" >/dev/null 2>&1; then pass "$desc"; else fail "$desc"; fi
}
check_not() { # passes when the command fails
  local desc="$1"; shift
  if "$@" >/dev/null 2>&1; then fail "$desc"; else pass "$desc"; fi
}

cleanup() { compose down -v --remove-orphans >/dev/null 2>&1 || true; }
trap cleanup EXIT

if [[ ! -f compose.yaml ]]; then
  echo "compose.yaml not found" >&2
  exit 1
fi
if [[ ! -f "$ENV_FILE" ]]; then
  echo "$ENV_FILE not found: run 'cp .env.example .env' first" >&2
  exit 1
fi

# Read the env file as data (KEY=VALUE lines only), never execute it.
# Strip Windows line endings and one pair of surrounding quotes, as Compose does.
while IFS='=' read -r key value; do
  [[ "$key" =~ ^[A-Z_][A-Z0-9_]*$ ]] || continue
  value="${value%$'\r'}"
  if [[ "$value" =~ ^\"(.*)\"$ || "$value" =~ ^\'(.*)\'$ ]]; then
    value="${BASH_REMATCH[1]}"
  fi
  export "$key=$value"
done < "$ENV_FILE"

# curl talks to localhost directly, never through a proxy.
export NO_PROXY="127.0.0.1,localhost${NO_PROXY:+,$NO_PROXY}"
export no_proxy="$NO_PROXY"

S3_LOCAL="http://127.0.0.1:8333"
s3() { # s3 ACCESS_KEY SECRET_KEY curl-args...
  local ak="$1" sk="$2"; shift 2
  curl -sS --fail --max-time 10 --aws-sigv4 "aws:amz:${S3_REGION}:s3" --user "${ak}:${sk}" "$@"
}

echo "== Static checks"
check "compose.yaml is valid" compose config -q
check_not "compose.yaml contains no password literal" grep -q "dev_only_change_me" compose.yaml
check_not "refuses to start without the password variables" \
  env -i PATH="$PATH" HOME="${HOME:-/tmp}" docker compose -p "$PROJECT" --env-file /dev/null config -q

echo "== Start (docker compose up --wait)"
cleanup
if compose up -d --wait --wait-timeout 180 >/tmp/check-compose-up.log 2>&1; then
  pass "all services started and healthy"
else
  fail "all services started and healthy (see /tmp/check-compose-up.log)"
  compose ps -a
  exit 1
fi

for svc in postgres redis s3; do
  state=$(docker inspect -f '{{.State.Health.Status}}' "$(compose ps -q "$svc")" 2>/dev/null || echo missing)
  if [[ "$state" == "healthy" ]]; then pass "$svc is healthy"; else fail "$svc is healthy (got: $state)"; fi
done

echo "== Ports are published on localhost only"
published=$(for c in $(compose ps -q); do docker port "$c"; done)
# Each line looks like "5432/tcp -> 127.0.0.1:5432".
if [[ -n "$published" ]] && ! grep -qv -- '-> 127\.0\.0\.1:' <<<"$published"; then
  pass "every published port is bound to 127.0.0.1"
else
  fail "every published port is bound to 127.0.0.1"
  echo "$published"
fi
for p in 5432 6379 8333 8000; do
  if grep -qx "$p/tcp -> 127.0.0.1:$p" <<<"$published"; then
    pass "port $p published on 127.0.0.1"
  else
    fail "port $p published on 127.0.0.1"
  fi
done

echo "== PostgreSQL"
psql_as() { # psql_as URL sql
  compose run --rm --no-deps -T --entrypoint psql postgres "$1" -v ON_ERROR_STOP=1 -tAc "$2"
}
check "connects with DATABASE_URL from .env" psql_as "$DATABASE_URL" "select 1"
wrong_db_url="postgresql://${POSTGRES_USER}:wrong-password@postgres:5432/${POSTGRES_DB}"
check_not "rejects a wrong password" psql_as "$wrong_db_url" "select 1"
check "can write a row" psql_as "$DATABASE_URL" "create table compose_check (v text); insert into compose_check values ('kept')"

echo "== Redis"
redis_cli() { compose exec -T redis redis-cli --no-auth-warning "$@"; }
if [[ "$(redis_cli -a "$REDIS_PASSWORD" ping)" == "PONG" ]]; then pass "PING with REDIS_PASSWORD"; else fail "PING with REDIS_PASSWORD"; fi
# Capture output first: piping into `grep -q` under pipefail can fail at random
# (grep exits early, the writer gets SIGPIPE).
out=$(redis_cli ping 2>&1 || true)
if grep -q NOAUTH <<<"$out"; then pass "rejects commands without password"; else fail "rejects commands without password"; fi
out=$(redis_cli -a wrong-password ping 2>&1 || true)
if grep -Eq 'WRONGPASS|NOAUTH' <<<"$out"; then pass "rejects a wrong password"; else fail "rejects a wrong password"; fi
check "can write a key" redis_cli -a "$REDIS_PASSWORD" set compose_check kept

echo "== Object storage (S3 API)"
check "bucket $S3_BUCKET exists" s3 "$S3_ACCESS_KEY_ID" "$S3_SECRET_ACCESS_KEY" -I "$S3_LOCAL/$S3_BUCKET/"
check "uploads an object" s3 "$S3_ACCESS_KEY_ID" "$S3_SECRET_ACCESS_KEY" -X PUT -H "Content-Type: text/plain" --data-binary "kept" "$S3_LOCAL/$S3_BUCKET/compose-check.txt"
if [[ "$(s3 "$S3_ACCESS_KEY_ID" "$S3_SECRET_ACCESS_KEY" "$S3_LOCAL/$S3_BUCKET/compose-check.txt" 2>/dev/null)" == "kept" ]]; then
  pass "downloads the same object"
else
  fail "downloads the same object"
fi
check_not "rejects a wrong secret key" s3 "$S3_ACCESS_KEY_ID" wrong-secret "$S3_LOCAL/$S3_BUCKET/compose-check.txt"
check_not "rejects anonymous reads" curl -sS --fail --max-time 10 "$S3_LOCAL/$S3_BUCKET/compose-check.txt"
check_not "rejects anonymous uploads" curl -sS --fail --max-time 10 -X PUT --data-binary "x" "$S3_LOCAL/$S3_BUCKET/anon.txt"
check_not "does not auto-create a missing bucket on upload (like R2)" \
  s3 "$S3_ACCESS_KEY_ID" "$S3_SECRET_ACCESS_KEY" -X PUT --data-binary "x" "$S3_LOCAL/no-such-bucket-check/x.txt"

echo "== Backend (API, worker, beat: one image, three commands)"
for svc in backend worker beat; do
  state=$(docker inspect -f '{{.State.Status}}' "$(compose ps -q "$svc")" 2>/dev/null || echo missing)
  if [[ "$state" == "running" ]]; then pass "$svc is running"; else fail "$svc is running (got: $state)"; fi
done
API="http://127.0.0.1:8000"
# No healthcheck yet (GET /health is the next roadmap item): wait for uvicorn.
for _ in $(seq 1 30); do curl -s -o /dev/null --max-time 2 "$API/" && break; sleep 1; done
body_file=$(mktemp)
headers=$(curl -sS -D - -o "$body_file" --max-time 5 "$API/compose-check-missing" || true)
body=$(cat "$body_file" 2>/dev/null || true)
rm -f "$body_file"
if [[ "$body" == '{"error":{"code":"NOT_FOUND","message":"Not found"}}' ]]; then
  pass "unknown path returns the unified error format"
else
  fail "unknown path returns the unified error format (got: $body)"
fi
if grep -qi '^x-request-id: ' <<<"$headers"; then pass "response has X-Request-ID"; else fail "response has X-Request-ID"; fi
if [[ "$(compose exec -T backend id -u 2>/dev/null)" =~ ^[1-9][0-9]*$ ]]; then
  pass "backend runs as a non-root user"
else
  fail "backend runs as a non-root user"
fi
out=$(compose exec -T worker celery -A travelapp.workers.celery_app inspect ping --timeout 10 2>&1 || true)
if grep -q pong <<<"$out"; then pass "worker answers a ping through Redis"; else fail "worker answers a ping through Redis"; fi
if grep -q "dev_only_change_me" "$ENV_FILE"; then
  # Must fail for the right reason, and the error must not print the password.
  out=$(compose run --rm --no-deps -T -e APP_ENV=production backend \
    python -c "from travelapp.core.config import Settings; Settings()" 2>&1 || true)
  if grep -q "production refuses the example password" <<<"$out" && ! grep -q "dev_only_change_me" <<<"$out"; then
    pass "production mode refuses the example passwords (without printing them)"
  else
    fail "production mode refuses the example passwords (without printing them)"
  fi
fi

echo "== Data survives a restart (down without -v, then up)"
compose down >/dev/null 2>&1
if compose up -d --wait --wait-timeout 180 >/tmp/check-compose-up.log 2>&1; then
  pass "restarted and healthy"
else
  fail "restarted and healthy (see /tmp/check-compose-up.log)"
fi
if [[ "$(psql_as "$DATABASE_URL" "select v from compose_check" 2>/dev/null)" == "kept" ]]; then pass "postgres row kept"; else fail "postgres row kept"; fi
if [[ "$(redis_cli -a "$REDIS_PASSWORD" get compose_check 2>/dev/null)" == "kept" ]]; then pass "redis key kept"; else fail "redis key kept"; fi
if [[ "$(s3 "$S3_ACCESS_KEY_ID" "$S3_SECRET_ACCESS_KEY" "$S3_LOCAL/$S3_BUCKET/compose-check.txt" 2>/dev/null)" == "kept" ]]; then
  pass "object kept"
else
  fail "object kept"
fi

echo
if [[ "$failures" -eq 0 ]]; then
  echo "compose check: all checks passed"
else
  echo "compose check: $failures check(s) failed"
  exit 1
fi
