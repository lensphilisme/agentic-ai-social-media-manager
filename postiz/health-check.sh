#!/usr/bin/env bash
# health-check.sh — wait for the Postiz sidecar API to answer, report ok/fail.
#
# Uses the SAME endpoint our backend client uses for health:
#   GET {POSTIZ_BASE_URL}/api/public/v1/is-connected
# (backend/integrations/postiz.py :: is_connected()), with the org API key
# sent verbatim in the Authorization header (NOT Bearer).
#
# Usage:
#   ./health-check.sh [--wait SECONDS] [--base URL]
# Defaults: reads POSTIZ_BASE_URL and POSTIZ_API_KEY from .env in this
# directory (or the environment); base defaults to http://127.0.0.1:4007;
# --wait defaults to 60s, polling every 5s. Exit 0 = ok, 1 = fail.
# Requires: curl. No Docker, no server access needed — plain HTTP only.
set -u

BASE="${POSTIZ_BASE_URL:-}"
KEY="${POSTIZ_API_KEY:-}"
WAIT=60

# Load .env next to this script if present (only the two vars we need).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f "$SCRIPT_DIR/.env" ]; then
  # shellcheck disable=SC1091
  set -a; . "$SCRIPT_DIR/.env" 2>/dev/null || true; set +a
  BASE="${POSTIZ_BASE_URL:-$BASE}"
  KEY="${POSTIZ_API_KEY:-$KEY}"
fi

while [ $# -gt 0 ]; do
  case "$1" in
    --wait) WAIT="${2:-60}"; shift 2 ;;
    --base) BASE="$2"; shift 2 ;;
    -h|--help)
      echo "Usage: $0 [--wait SECONDS] [--base URL]"
      echo "Checks GET <base>/api/public/v1/is-connected with POSTIZ_API_KEY."
      exit 0 ;;
    *) echo "Unknown argument: $1" >&2; exit 1 ;;
  esac
done

BASE="${BASE:-http://127.0.0.1:4007}"
BASE="${BASE%/}"
URL="$BASE/api/public/v1/is-connected"

if [ -z "${KEY:-}" ]; then
  echo "FAIL: POSTIZ_API_KEY is not set (in .env or environment)."
  echo "Create an org API key in the Postiz dashboard first (see DEPLOY.md step 5)."
  exit 1
fi

echo "Checking Postiz at $URL (waiting up to ${WAIT}s)..."
elapsed=0
while [ "$elapsed" -le "$WAIT" ]; do
  code="$(curl -s -o /tmp/postiz-health-body.txt -w '%{http_code}' \
    --max-time 10 -H "Authorization: $KEY" "$URL" 2>/dev/null || true)"
  [ -z "$code" ] && code="000"
  if [ "$code" = "200" ]; then
    echo "OK: Postiz answered 200 on /api/public/v1/is-connected after ${elapsed}s."
    echo "Response: $(head -c 300 /tmp/postiz-health-body.txt)"
    exit 0
  fi
  if [ "$code" = "401" ]; then
    echo "FAIL: Postiz answered 401 — the API key is missing, wrong, or belongs to no org."
    echo "Check POSTIZ_API_KEY (raw key in Authorization header, NOT Bearer) and re-create it in the dashboard."
    exit 1
  fi
  if [ "$code" != "000" ]; then
    echo "  ... HTTP $code after ${elapsed}s, retrying (is Postiz still starting?)"
  else
    echo "  ... no connection after ${elapsed}s, retrying (is the sidecar up? port 4007?)"
  fi
  sleep 5
  elapsed=$((elapsed + 5))
done

echo "FAIL: Postiz did not answer 200 within ${WAIT}s at $URL."
echo "Check: docker compose ps / docker compose logs postiz (see DEPLOY.md troubleshooting)."
exit 1
