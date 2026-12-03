#!/usr/bin/env bash
# Flagship demo — the whole range, no Docker, no disk-heavy images.
#
# Runs the full cat-and-mouse as local Python processes: core API (SQLite, no
# Redis needed), the vulnerable target + honeypot, the blue sentinel (detect +
# contain), the Astra-1 spacecraft simulator + mission control, the RF replay,
# and a STATE-ACTOR adversary that goes for the satellite. After a minute it
# prints the four scoreboards and the director's after-action report.
#
# Needs only Python 3.11+. First run builds a local venv (~a minute); no Docker.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
DUR="${DEMO_SECONDS:-60}"
VENV="${DEMO_VENV:-$ROOT/.venv-demo}"
PY="$VENV/bin/python"
TOKEN="demo-token"
DB="$ROOT/.demo.db"

echo "==> Preparing demo venv (first run installs deps)…"
[ -x "$PY" ] || python3 -m venv "$VENV"
# Install per-service so differing pins resolve one at a time (core and
# mission-control pin different numpy patch versions; both run on the newer one).
"$PY" -m pip install -q -r services/core/requirements.txt >/dev/null 2>&1
"$PY" -m pip install -q -r services/space-guard/mission-control/requirements.txt \
    flask==3.0.0 paramiko==3.4.0 >/dev/null 2>&1

# Clear any processes left over from an interrupted previous run so the
# spacecraft ports are free (a second simulator would corrupt telemetry).
pkill -9 -f "nebulaX-orbitGuard/services/.*/main.py" 2>/dev/null || true
pkill -9 -f "uvicorn main:app" 2>/dev/null || true
sleep 1

rm -f "$DB"
PIDS=()
cleanup() { for p in "${PIDS[@]:-}"; do kill "$p" 2>/dev/null || true; done; rm -f "$DB"; }
trap cleanup EXIT

start() { ( cd "$1" && shift && env "$@" "$PY" -u main.py ) >/dev/null 2>&1 & PIDS+=("$!"); }

echo "==> Starting core API…"
( cd services/core && env GROUND_TRUTH_TOKEN="$TOKEN" REDIS_URL="redis://127.0.0.1:1/0" \
    DATABASE_URL="sqlite+aiosqlite:///$DB" "$PY" -m uvicorn main:app --port 8000 ) >/dev/null 2>&1 &
PIDS+=("$!")
for _ in $(seq 1 40); do curl -s localhost:8000/ >/dev/null 2>&1 && break; sleep 0.5; done

echo "==> Starting targets, blue, space, RF, and the adversary…"
( cd services/target/public-web && env CORE_HOST=127.0.0.1 "$PY" app.py ) >/dev/null 2>&1 & PIDS+=("$!")
# Blue runs alert-only in the demo so the state-actor reaches the satellite and
# the cyber->space detection fires. Set AUTO_CONTAIN=true to watch blue instead
# shut the adversary down (proven in the test suite and docs/RUNNING.md).
start services/blue-team/detection-engine CORE_HOST=127.0.0.1 POLL_SECONDS=1 AUTO_CONTAIN="${DEMO_AUTO_CONTAIN:-false}"
start services/space-guard/spacecraft-sim
start services/space-guard/mission-control CORE_HOST=127.0.0.1 SPACECRAFT_HOST=127.0.0.1 MC_ADVERTISED_IP=127.0.0.1 MC_API_PORT=8001 TELEMETRY_SUMMARY_SECONDS=8
start services/space-guard/rf-ingest CORE_HOST=127.0.0.1 RF_INTERVAL=5
sleep 3
( cd services/red-team/attack-engine && env CORE_HOST=127.0.0.1 WEB_TARGET=http://127.0.0.1:5000 \
    SSH_TARGET=127.0.0.1 SPACECRAFT_HOST=127.0.0.1 ADVERSARY_PROFILE=state_actor \
    GROUND_TRUTH_TOKEN="$TOKEN" "$PY" main.py ) >/dev/null 2>&1 & PIDS+=("$!")

echo "==> Exercise running for ${DUR}s…"
sleep "$DUR"

echo ""
echo "================ SCOREBOARDS ================"
curl -s localhost:8000/scores | "$PY" -m json.tool
echo ""
echo "================ AFTER-ACTION ==============="
curl -s localhost:8000/director/afteraction | "$PY" -m json.tool
echo ""
echo "(demo complete — processes stopped, demo DB removed)"
