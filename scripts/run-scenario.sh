#!/usr/bin/env bash
# Run the flagship cyber->space scenario on a laptop, lean on disk and memory.
#
# What it starts (~10 containers): core stack (postgres, redis, core-api),
# dashboard, the vulnerable target + honeypot, the evidence-correlation detector,
# the red attacker, the Astra-1 spacecraft SIMULATOR (not cFS — no multi-hundred-MB
# flight-software build), and mission control. The whole red-vs-blue-vs-space
# story runs; only the flight-software authenticity is simulated. For the real
# NASA cFS flight computer, use `docker compose --profile full up` instead.
#
# Disk: ~2.5-3 GB of images (shared python base + dashboard).
# Memory: ceiling ~3.5 GB — give Docker Desktop at least 4 GB (Settings ->
# Resources), 6 GB comfortable.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "==> Building the shared Python base image (no-op if present)…"
./scripts/build_base.sh

echo "==> Building + starting the scenario profile…"
docker compose --profile scenario up -d --build

cat <<'EOF'

==> Scenario is starting. Open:
    Dashboard        http://localhost:3000   → pick a surface:
                       • The Range (wargame): /range → /red /blue /space /fusion
                       • OSINT Tool:          /osint  (space + cyber SA, open)
    Mission Control  http://localhost:8001/status
    Core API         http://localhost:8000/scores

    Logs:  docker compose --profile scenario logs -f mission-control red-attacker
    Stop:  docker compose --profile scenario down

Tip: tight on disk? After stopping, reclaim build cache with:
    docker image prune -f && docker builder prune -f
EOF
