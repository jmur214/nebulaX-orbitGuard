# Where we are (living doc)

> [← docs index](README.md)
>
> **Last updated:** 2026-12-03

This is the first doc to read when you (or anyone) opens the project cold. Keep it short and current. When something material changes, edit this file and append to [../CHANGELOG.md](../CHANGELOG.md).

## Where we are

NebulaX is a complete four-role cyber range. An adaptive adversary attacks the Astra Dynamics ground network and can reach the satellite's command link; blue detects from evidence only and contains the attacker for real; Space Ops runs Astra-1 on real NASA cFS flight software (or a faithful simulator) and catches unauthorized commands from telemetry alone; a director grades everyone with a cross-domain timeline, an after-action report, and one fused DEFCON. See the whole thing in one command, no Docker: `./scripts/demo-local.sh`. Run modes and laptop/disk guidance: [RUNNING.md](RUNNING.md).

It ingests **real OSINT**: live NORAD satellite TLEs (CelesTrak), CVEs (NVD) enriched with CISA KEV + FIRST EPSS, botnet C2 indicators (abuse.ch), and space SA — launches (Launch Library 2), space weather (NOAA SWPC) and conjunction warnings — each with a cached fallback so it works offline too ([OSINT.md](OSINT.md)). That live intel also drives a **second surface**: a standalone OSINT situational-awareness tool at `/osint` (open, no login) — satellite catalog, KEV/EPSS-ranked CVEs, indicators, space SA, per-satellite risk fusion, SPARTA×ATT&CK coverage, indicator lookup, watchlists with alerting, and an exportable report. The platform root (`/`) chooses between the wargame **Range** and the **OSINT Tool**. The OrbitGuard space domain (live TLEs → SGP4 → ML attribution → six-module War Detector → 3D Cesium globe) remains the visual centerpiece; the globe now renders reliably from bundled Earth imagery. The project has CI (8 jobs: lint, core tests, migrations on real Postgres, service unit tests, a cFS build+boot integration, a no-Docker end-to-end demo smoke, compose validation, dashboard build) and ~140 tests.

Recent overhaul (2026-05-15/16) reduced the resource footprint and fixed the long-standing 3D-globe ghosting issue. The dashboard now polls every 5 s (was 2 s), satellites replace rather than merge, orbit fetch failures surface in the UI instead of silently breaking, and the dashboard image is multi-stage. All 24 Python services share a `nebulax-python-base` image to dedupe disk and rebuilds. Postgres now auto-prunes events older than 7 days (configurable, `EVENT_RETENTION_DAYS=0` disables).

## In flight

| Workstream | Status | Notes |
|---|---|---|
| Workstream B — 3D globe fix | ✅ Done 2026-05-16 | space.js state merge replaced with replace; DEBUG-SAT-1 fallback removed; orbit error UI added |
| Workstream D — small bug polish | ✅ Done 2026-05-16 | EventType enum gap, ST_USER alias, Redis cache, SQL echo, CORS, GEOSentinel comment |
| Workstream A — resource overhaul | ✅ Done 2026-05-16 | Shared Python base + 24 Dockerfiles migrated; dashboard multi-stage; `minimal` profile; event retention; `.dockerignore` everywhere; `dev.sh` is canonical |
| Workstream C — documentation system | ✅ Done 2026-06-12 | Doc system in place; stale root docs archived; `docs/` is canonical |
| de421.bsp dedup (A6) | ✅ Done 2026-06-12 | Unused root `de421.bsp` + `.download` removed (tracker keeps its own copy); Cesium dist untracked (regenerated at build) |
| Archive old root NebulaX_*.md docs | ✅ Done 2026-06-12 | Moved to tracked `archive/2025-12/` with an index README; `docs/` is now the single canonical set |

### Project overhaul (in progress)

| Phase | Status | Notes |
|---|---|---|
| Phase 0 — repo hygiene + doc consolidation | ✅ Done 2026-06-12 | ~35 MB of bloat untracked (de421 dupes, Cesium dist); stale root docs archived |
| Phase 1 — engineering foundation | ✅ Done 2026-06-12 | CI (5 jobs), 34-test pytest suite for core-api, all deps pinned, Alembic migrations replace create_all. Found+fixed a real NaN-orbit bug along the way |
| Old Phase 2/3 (DEFCON fix, dashboard polish) | ↪ Superseded | Folded into the new direction in [VISION.md](VISION.md): per-role scoreboards replace the shared DEFCON |
| Vision agreed | ✅ 2026-12-02 | [VISION.md](VISION.md): adaptive red vs. evidence-driven blue, cFS satellite (build+boot verified in a Linux container), RTL-SDR, cloud-hosted lab |
| Build step 1 — realism foundation | ✅ Done 2026-12-02 | Evidence vs. ground-truth streams enforced by core; red reports to ground truth; blue sentinel correlates evidence only; real Suricata sensor with pcap-replay CI; truthful honeypot; 9 random generators retired to `legacy` |
| Build step 2 — cFS satellite + mission control | ✅ Done 2026-12-02 | Astra-1 runs real NASA cFS; mission control commands it over CCSDS, decodes telemetry, flies a real orbit with contact windows, and catches unauthorized commands from telemetry. CI boots the real flight software. |
| Build step 3 — role dashboards + scoring | ✅ Done 2026-12-03 | Four-role `/scores` (red/blue/space/director); per-role dashboard scoreboards; single fused DEFCON. Old `/game/state` removed. |
| Laptop/disk fit | ✅ Done 2026-12-03 | Lightweight spacecraft simulator (no cFS build); lean `scenario` profile (~10 containers, bounded memory); `docs/RUNNING.md`. |
| OSINT ingestion (demo + tool) | ✅ Done 2026-12-03 | Real feeds in: satellites (CelesTrak), CVEs (NVD), IOCs (abuse.ch), each live-or-cached. [OSINT.md](OSINT.md). |
| OSINT tool — second surface | ✅ Done 2026-12-03 | Standalone `/osint` space+cyber SA console (distinct from the Range): `/osint` API, KEV+EPSS CVE enrichment, space SA feeds (launches/weather/conjunctions), per-satellite risk fusion, SPARTA×ATT&CK, indicator lookup, watchlists+alerting, exportable report. Platform root chooses Range vs OSINT Tool. |

## Recent changes

See [../CHANGELOG.md](../CHANGELOG.md) for the full log. Last ~5 entries:

- **2026-12-03** — Build step 3 + laptop fit: four-role scoreboards (`/scores`, replacing `/game/state`) with per-role dashboard panels and one fused DEFCON; a lightweight CCSDS spacecraft simulator so the full cyber→space scenario runs without building cFS; lean `scenario` compose profile (~10 bounded containers); `docs/RUNNING.md` with three run modes and disk/memory guidance.
- **2026-12-02** — Build step 2: Astra-1 flight computer on real NASA cFS (pinned, containerized); Astra-1 Mission Control (CCSDS commanding, telemetry decode, real orbit + contact windows, unauthorized-command detection from the command counter); red command-link attack (T0855); CI `spacecraft` job boots the real flight software. The cyber→space link is live.
- **2026-12-02** — Build step 1: evidence vs. ground-truth streams; red reports to ground truth; blue detects from evidence; real Suricata network sensor; truthful honeypot; random generators retired.
- **2026-06-12** — Overhaul Phase 1: GitHub Actions CI (lint, tests, real-Postgres migration check, compose validation, dashboard build); 34-test pytest suite for core-api; Alembic migrations replace startup `create_all`; every `requirements.txt` fully pinned; ruff correctness lint clean; fixed NaN-orbit bug for malformed TLEs.
- **2026-06-12** — Overhaul Phase 0: removed unused root `de421.bsp` (+`.download`), untracked the auto-generated Cesium dist (~35 MB total off the index), and archived the stale Dec-2025 root `NebulaX_*.md` docs into tracked `archive/2025-12/`. `docs/` is now the single canonical doc set.
- **2026-05-16** — Documentation system landed: docs/README.md hub, PROJECT/STATUS/ROADMAP/PROJECT_MAP/DEVELOPMENT created; root README rewritten to point at docs/.
- **2026-05-16** — Workstream A complete: shared `nebulax-python-base` image, 24 service Dockerfiles migrated, dashboard multi-stage, `minimal` profile, `.dockerignore` files, postgres event retention (default 7 days).
- **2026-05-16** — Workstream D complete: `EventType` enum filled out, `SPACETRACK_USER`/`PASS` aliases, Redis orbit cache re-enabled, `SQL_ECHO` env var, `CORS_ORIGINS` env var, GEOSentinel limitation documented.
- **2026-05-16** — Workstream B complete: 3D globe state-merge bug fixed; DEBUG-SAT-1 fallback removed; orbit fetch hardened; Cesium Ion token behind env var.
- **2026-05-15** — Plan written (`~/.claude/plans/snazzy-weaving-wigderson.md`) for the four-workstream cleanup.

## Known issues (small, deferred)

- GEOSentinel "drift detection" only matches sat names (LUCH/OLYMP) — true longitude-tracking is on the roadmap.
- `Context_docs/` is a frozen Dec 5 2025 snapshot used for AI agent context-loading; do not edit. See [`../Context_docs/`](../Context_docs/).
