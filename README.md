# NebulaX // OrbitGuard

**A cyber-physical fusion range.** Live NORAD satellite telemetry + automated adversary emulation + a single dashboard that correlates the two.

About 27 Docker microservices around a FastAPI event bus, a Next.js + Cesium dashboard, and an ML-powered satellite-attribution pipeline.

## Get started

```bash
./dev.sh                    # hybrid dev (backend in Docker, dashboard on host) — recommended
docker compose --profile minimal up     # 6-container "just show me satellites" demo
docker compose --profile full up        # all ~27 containers
```

→ Then open <http://localhost:3000/space>

**On a laptop / tight on disk?** See [docs/RUNNING.md](docs/RUNNING.md) — the `./dev.sh` hybrid and the lean `scenario` profile (spacecraft simulator, ~10 containers) run the whole story without building NASA cFS.

For a full setup walkthrough see [docs/QUICKSTART.md](docs/QUICKSTART.md). For the daily dev recipes (profiles, env vars, troubleshooting), see [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Documentation

This repo has a **documentation system** at [`docs/`](docs/), not a doc pile. Start here:

| If you want to know… | Read |
|---|---|
| What this project is | [docs/PROJECT.md](docs/PROJECT.md) |
| Where things are right now | [docs/STATUS.md](docs/STATUS.md) |
| Where it's headed (north star) | [docs/VISION.md](docs/VISION.md) |
| Where it's going | [docs/ROADMAP.md](docs/ROADMAP.md) |
| What every folder/file does | [docs/PROJECT_MAP.md](docs/PROJECT_MAP.md) |
| The space-domain centerpiece | [docs/ORBITGUARD.md](docs/ORBITGUARD.md) |
| The system architecture and event schema | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| What every service does | [docs/SERVICES.md](docs/SERVICES.md) |

The full docs index lives at [docs/README.md](docs/README.md). Recent changes are in [CHANGELOG.md](CHANGELOG.md).

## What's in it

- **OrbitGuard** — live NORAD TLEs → Skyfield SGP4 propagation → ML country attribution → six-module Space War Detector → 3D Cesium globe with click-to-orbit polylines. The technical centerpiece. See [docs/ORBITGUARD.md](docs/ORBITGUARD.md).
- **Red team** — an adaptive adversary with a kill chain and profiles (noisy / stealthy / state-actor): recon → initial access (SSH brute / SQLi) → objective (data exfiltration or an unauthorized spacecraft command). Reacts to being contained.
- **Blue team** — detects from evidence only (victim logs + a real Suricata sensor), then **contains** the attacker for real (blocks the source IP, which the targets enforce). Scored on coverage, time-to-detect and time-to-contain.
- **Target environment** — intentionally vulnerable Flask app + simulated identity/SMB services.
- **Space segment** — Astra-1 runs real NASA cFS flight software (or a faithful simulator); mission control commands it over CCSDS and catches unauthorized commands from telemetry alone. Receive-only RF replay brings in GPS-interference and satellite passes (RTL-SDR-ready).
- **Real OSINT ingestion** — live NORAD satellite TLEs (CelesTrak), CVEs (NVD) enriched with CISA KEV + FIRST EPSS, botnet C2 indicators (abuse.ch), and space SA (launches, NOAA space weather, conjunction warnings), each with a cached fallback so it works offline too. Makes it a tool, not just a demo. See [docs/OSINT.md](docs/OSINT.md).
- **OSINT console (a second surface)** — the same live intel, as a standalone space + cyber situational-awareness console (`/osint`, open, no login): a briefing with posture and a ranked attention queue; a live SGP4 globe with time control; **its own conjunction screening of the catalog** with encounter replay; an RTL-SDR pass planner; CVEs ranked by KEV→EPSS→CVSS and matched to your stack; threat indicators; SPARTA×ATT&CK; watchlists; exportable report. One platform, two surfaces.
- **Four roles, four scoreboards** — Red, Blue, Space Ops and a Director with a cross-domain timeline, after-action report, and one fused DEFCON (`/scores`, `/director/*`).
- **Fusion Center** — Next.js dashboard with a per-role view for each, plus the OSINT tool.

See a full run in one command (no Docker): `./scripts/demo-local.sh`.

## Legal

For authorized security research, education, and training in isolated lab environments only. The vulnerable services are simulated targets — never deploy against production systems. All simulated within Docker's bridge network; no real external network connections are made.
