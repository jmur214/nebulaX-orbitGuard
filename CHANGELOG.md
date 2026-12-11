# Changelog

Notable changes to NebulaX/OrbitGuard, newest first. For current state, see [docs/STATUS.md](docs/STATUS.md); for the future, see [docs/ROADMAP.md](docs/ROADMAP.md).

## 2026-12-11 — Real conjunction screening, encounter replay, RTL-SDR pass planner

The space side no longer leans on illustrative data.

- **Conjunction screening** (`sat-feed/screening.py`): SGP4 over the whole
  catalog for 72 h, altitude-band prefilter, sub-second TCA refinement; miss
  distance, relative speed, altitude and the RIC miss vector. Replaces the
  sample conjunctions (space-intel now only ingests an external CDM feed if
  `CONJUNCTION_URL` is set). TCAs keep millisecond precision: second rounding
  put the browser replay 8 km off at 15 km/s.
- **Astra-1 gets its own orbit.** Its "default" element set was the ISS's
  (NORAD 25544), so it would have screened as a collision with the ISS. It now
  flies its own sun-synchronous 835 km orbit (NORAD 99001), shared by mission
  control and the OSINT catalog, and its encounters drive the posture.
  Others' near misses are summarised, not escalated.
- **CelesTrak SATCAT** ownership, object type, launch date/site and radar
  cross-section for every object (no more "UNK").
- **Globe time control and encounter replay:** scrub −24 h to +72 h at
  1×–600×; any close approach replays with both orbits, live separation, TCA
  countdown and the RIC miss vector.
- **Pass planner** for a receive-only RTL-SDR: 48 h of passes over a chosen
  station for ISS, Meteor-M2 3/4 and SO-50 (+ Astra-1), with sky plots,
  downlink frequencies, peak Doppler and antenna suggestions.
- Watchlist satellite watches match either side of an encounter; watch hits no
  longer escalate posture on their own (capped at High).

## 2026-12-10 — OSINT console redesign

The OSINT surface is rebuilt as an analyst console rather than a set of tables.

- **Briefing** first screen: overall posture with its reason, a ranked "needs
  attention" queue across space and cyber, per-feed health (live / cached /
  stale / no data), and CVE exposure per asset you run. New `GET /osint/briefing`.
- **Live orbital globe** (canvas, no Cesium/WebGL): every catalog object
  propagated with SGP4 in the browser from its real TLE, computed day/night
  terminator, close approaches pulsing, click for orbit track and elements.
- **Dossiers** for satellites, CVEs, indicators, assets and launches: orbital
  elements from the TLE, CVSS vector, KEV date/product/ransomware use, ASN and
  hostname, links to NVD / CelesTrak / abuse.ch. Global search (`/`).
- **Your stack**: CVEs are matched to an inventory of what the platform runs
  (NASA cFS, OpenSSH, PostgreSQL, Apache httpd, Linux) and tagged space-segment /
  ground-segment / general. Matching is by product, so the console asks you to
  confirm versions rather than overclaiming.
- Feeders now carry CVSS vectors, KEV metadata, C2 hosting context and a
  live/cached flag per event.
- New type and palette across the dashboard: IBM Plex Sans / Condensed / Mono
  replace Courier; the platform home is redesigned to match.
- `scripts/osint_preview/build.sh` renders the console to one offline HTML file
  from the real components and real cached data; CI runs the snapshot step.

## 2026-12-07 — Real cached snapshots + live-format fixes

The bundled fallback data was a handful of hand-written records. It is now real
snapshots of each source, which also exposed three bugs that only real data hits.

- **Cached samples are real data.** 155 TLEs (CelesTrak `visual`, checksums
  verified), 125 NVD CVE 2.0 records with their real FIRST EPSS scores, the
  CISA KEV catalog subset that covers them (catalog 2026.12.04), the NOAA
  planetary K-index series, the Launch Library 2 manifest, and the Feodo
  Tracker blocklist. The CVE set includes real space-segment software CVEs
  (NASA cFS, NASA CryptoLib, NASA AIT-Core, Yamcs, OpenC3 COSMOS, Open MCT).
- **Fix: NOAA Kp parser.** NOAA now serves an array of objects, which the
  parser (written for the old array-of-arrays form) raised on. Both forms are
  handled; the event also carries the last 24 readings as `history`.
- **Fix: launch parser.** Launch Library `mode=list` (what the feeder requests)
  returns `pad`/`location`/`lsp_name` as flat strings; the parser assumed
  nested objects and raised. Both modes are handled.
- **Fix: satellite identity.** The catalog de-duplicated by name, collapsing
  155 real objects to 87 (many rocket bodies share a name). It now keys on
  NORAD id.

## 2026-12-03 — The OSINT tool (second surface)

Turns the real-OSINT data into a standalone **space + cyber situational-awareness
tool** that is distinct from, but part of, the wargame — one platform, two
surfaces over the same event bus. The platform root (`/`) now chooses between
**The Range** (the wargame, `/range`) and the **OSINT Tool** (`/osint`, open, no
login).

- **`/osint` API (core, `osint.py` — pure, unit-tested).** `overview`,
  `satellites` (search/filter), `cves` (KEV→EPSS→CVSS priority), `iocs`, `space`
  (conjunctions/launches/weather), `risk`, `lookup`, `frameworks`, `watchlist`
  (+ `/hits`), `report`.
- **CVE enrichment.** `cve-feeder` now enriches `VULN_REPORT` with CISA KEV
  (actively-exploited, ransomware flag) and FIRST EPSS (exploit probability),
  live-or-cached; KEV raises severity.
- **Space SA feeder (`space-guard/space-intel`, new).** Launch Library 2
  launches, NOAA SWPC planetary K-index (geomagnetic-storm detection), and
  conjunction/close-approach warnings (CDM/SOCRATES) → `LAUNCH_UPCOMING`,
  `SPACE_WEATHER`, `CONJUNCTION`. Cached fallback; `scenario`/`space`/`full`/`intel`.
- **Fusion & risk.** `/osint/risk` scores each satellite from its closest
  conjunction and a shared environment factor (geomagnetic storm, GNSS
  interference, actively-exploited **ground-segment** CVEs) — the cyber feeds now
  move the space risk picture.
- **Frameworks.** `/osint/frameworks` maps observed ATT&CK techniques onto a
  curated SPARTA (space) tactic/technique matrix.
- **Watchlists + alerting.** Watch a satellite / IP / CVE / keyword; `/hits`
  returns severity-ranked matches against live intel with a reason.
- **Report export.** `/osint/report?format=html|md|json` — a clean, print-friendly
  browser report, Markdown for tickets, or JSON for machines.
- **Dashboard.** New `/osint` console (9 views, amber "intel" identity distinct
  from the Range) and a platform root chooser; the wargame mission-select moved
  to `/range`. Fixed a tab-switch crash (views no longer receive the previous
  tab's data shape) and hardened every view against unexpected shapes.
- compose: `space-intel` added (96M cap); CI: space-intel parser tests +
  report/osint/watchlist/frameworks core tests. ~100 core tests.

## 2026-12-03 — Real OSINT ingestion (demo + tool)

Feeds real open-source intelligence in, so the project works as a tool, not only
a scripted demo. Every connector is live-when-reachable, cached-when-not, with a
pure parser unit-tested against the real response format.

- **Satellites (`space-guard/sat-feed`, new).** Lean feeder: real NORAD TLEs from
  CelesTrak (`CELESTRAK_GROUP`, default `visual`), propagated to live positions
  with Skyfield, emitted as positioned `TLE_UPDATE` so the globe is populated
  without the heavy ML `space-tracker`. Bundled cached real TLE set as fallback —
  the globe is never empty. In the `scenario` profile.
- **CVEs (`intel/cve-feeder`, reworked).** Real NVD CVE 2.0 API → `VULN_REPORT`
  with CVE id / CVSS / severity / description (replaces the random 3-CVE loop).
  Optional `NVD_API_KEY`.
- **Threat intel (`intel/ioc-manager`, reworked).** Real abuse.ch Feodo Tracker
  botnet C2 IPs (no key), or ThreatFox with a free `THREATFOX_API_KEY` → new
  `IOC_REPORT` events; IP indicators carry `related_ip` for blue cross-reference
  (replaces the random sync).
- compose: `sat-feed` + the intel feeds added to `scenario` (now a full real-data
  showcase, 13 bounded containers, ~3.7 GB ceiling); new `docs/OSINT.md`.
- Created a per-repo cloud environment allowing the OSINT hosts (celestrak.org,
  services.nvd.nist.gov, feodotracker.abuse.ch, threatfox-api.abuse.ch) so the
  live feeds work when the stack runs in the cloud.

Verified: parsers pass against real-format fixtures (sat-feed 7, cve 5, ioc 4);
the feeds published real data to core via the cached path (Log4Shell/xz CVEs;
Emotet/Dridex/QakBot C2 IOCs; 30 positioned satellites). Live HTTP wasn't
exercised in this sandbox (network-restricted); the fallback guarantees it still
populates, and the hosts are allow-listed for live use.

## 2026-12-03 — Build step 4: full exercise + flagship demo

The range is a complete cat-and-mouse now, end to end.

- **Blue containment** — detection drives a real response: on a HIGH/CRITICAL
  detection blue blocks the source IP (`/defense/*`), which target-web and the
  honeypot enforce (`ACCESS_BLOCKED`). Scored as time-to-contain. Verified live.
- **Adaptive adversary** — `planner.py` replaces random choice with a kill chain
  (recon → initial access → objective) under profiles (noisy / stealthy /
  state_actor) that react to being contained. Unit-tested.
- **Director** — `/director/timeline` (cross-domain narrative) and
  `/director/afteraction` (verdict + recommendations); dashboard timeline panel.
- **RF** — receive-only `rf-ingest` replays recorded GPS-interference and
  satellite-pass captures into the space picture (RTL-SDR/Pi-ready).
- **Flagship demo** — `scripts/demo-local.sh` runs the whole thing as local
  Python processes (no Docker) and prints the four scoreboards + after-action.
  Added as a CI end-to-end smoke.
- **Fixes found by building the demo:** core now runs without Redis (it is only
  a cache); mission-control's API port is configurable (was colliding with core
  on one host); the spacecraft simulator no longer uses SO_REUSEADDR (a second
  instance now fails loudly instead of corrupting the command counter); scoring
  counts *distinct incidents* instead of summing repeated alerts, and matches
  detections to actions within a tolerance (so blue gets credit for catching
  near-simultaneous activity).

Tests across the repo: core 55, blue detections 24, Suricata 10, mission-control
18, spacecraft-sim 3, adversary 9, RF 7. All CI jobs green.

## 2026-12-03 — Build step 3 (role scoreboards) + laptop/disk fit

### Four-role scoring
- **`GET /scores`** replaces `/game/state`. Four scoreboards computed over both
  channels (red from ground truth, defenders from evidence): Red (objectives,
  techniques, assets), Blue (detection coverage, mean-time-to-detect, false
  positives), Space Ops (downlink, command authenticity, unauthorized commands,
  orbit), Director (mission impact + the single fused DEFCON). `scoring.py` is
  pure and unit-tested; the old red-vs-blue DEFCON and `GameState` schema are gone.
- **Dashboard:** a per-role `Scoreboard` panel on each page (red/blue/space →
  their role, fusion → director); `WarHeader` now shows the one fused DEFCON and a
  blue-detection-coverage bar instead of the tug-of-war. This also closes out the
  long-standing "two different DEFCONs" confusion.

### Runs on a laptop without melting it
- **Spacecraft simulator (`spacecraft-sim`).** A tiny Python service that speaks
  the exact CCSDS protocol of the cFS flight software, so the whole cyber→space
  scenario — commanding, telemetry, unauthorized-command detection — runs with no
  cFS build. ~10 MB image. Verified wire-compatible with the real flight software
  and end-to-end against mission control (same attack, same detection).
- **Lean `scenario` profile (~10 containers):** core stack, dashboard, target +
  honeypot, the evidence-correlation detector (blue-sentinel), red attacker,
  spacecraft-sim, mission control. No cFS build, no ML tracker, no host-
  networking (Suricata's net-sensor stays in full/blue) — portable to macOS. `./scripts/run-scenario.sh` builds + starts it.
- **Bounded memory:** every lean-profile container has a memory limit (ceiling
  ~3.9 GB); redis capped at 48 MB. Real cFS and the ML tracker stay in `full`.
- **Smaller cFS build:** the cFS Dockerfile and CI now shallow-fetch only the
  pinned commit instead of a full clone (much less transient disk).
- **`docs/RUNNING.md`:** three run modes (hybrid `./dev.sh`, lean `scenario`,
  `full`) with disk/memory/build-time costs and cleanup commands.

### CI
- `spacecraft` job also runs the simulator tests (fast, no cFS) and builds cFS
  via the shallow fetch.

Verified locally: ruff clean; core 41, blue 30, mission-control 18, spacecraft-sim
3 tests; dashboard builds; compose valid; scenario profile resolves to 10 bounded
services. Not yet verified on a real Docker daemon (none in the dev container):
the image builds and the full/scenario stacks coming up — first-run checks on your
Mac.

## 2026-12-02 — Build step 2: cFS satellite + mission control

The cyber->space link is live, proven against real flight software.

- **Astra-1 flight computer (`spacecraft`).** Containerizes NASA cFS — the
  open-source flight-software framework used on real missions — pinned to commit
  `52d6b2b`. Boots to CFE OPERATIONAL headless; commands on UDP 1234, telemetry
  on UDP 2234. Runs with `fs.mqueue.msg_max=256` (compose sysctl).
- **Astra-1 Mission Control (`mission-control`).** Commands the spacecraft over
  CCSDS (NASA MiniCmdUtil packet layout), decodes housekeeping telemetry, flies a
  real SGP4 orbit with ground-station contact windows, and exposes an operator
  API (`/status`, `/commandlog`, `/command`). Forwards health + authorized
  commands to the evidence stream.
- **Unauthorized-command detection (the thesis).** Mission control reconciles the
  spacecraft's executed-command counter (telemetry) against the commands it
  authorized. Any excess is an unauthorized command -> CRITICAL `THREAT_DETECTED`
  (MITRE ATT&CK ICS **T0855**), detected from telemetry alone — it never sees the
  attacker's packet. Mirrors the evidence-vs-ground-truth principle in orbit.
- **Red command-link attack.** `attack-engine` gains an `attack_satellite()`
  action (when `SPACECRAFT_HOST` is set): sends an unauthorized command to
  Astra-1's command port (a compromised-ground-host stand-in), logged to ground
  truth (T0855). cFS's command port is unauthenticated by design in the demo
  build — a realistic weak command link, and the hardening target.
- **Real orbit.** Astra-1 flies a real LEO TLE (shipped default; override with a
  Landsat 9 TLE via env). Contact windows over a configurable ground station.
- **Core.** New event types `SPACECRAFT_TELEMETRY`, `COMMAND_SENT`.
- **CI.** New `spacecraft` job builds cFS from source at the pinned commit, raises
  the mqueue limit, boots the real flight software, and runs the live
  integration: authorized command reconciles cleanly, injected command is caught.
- **Verified locally against live cFS:** 18 mission-control unit tests (command
  encode, telemetry decode on real captured packets, detector, orbit) + the live
  integration (downlink up, 1 authorized vs 2 unauthorized -> alert, 2
  unexplained). The flight log showed exactly 3 NO-OP executions.
- **Not yet verified:** the two Docker image builds and the full `--profile full`
  stack on a real Docker daemon (none in the dev container). CI builds cFS
  natively and the integration proves the command/telemetry path; the image
  builds are first-run checks on `docker compose --profile full up`.

## 2026-12-02 — Build step 1: realism foundation

- **Two streams on the bus.** New `events.channel` column (migration `0002`, backfills legacy `red.*` rows to ground truth). `POST /events/ingest` + `GET /events/recent` are **evidence**; `POST /truth/ingest` + `GET /truth/recent` are **ground truth**, gated by `X-Truth-Token` (`GROUND_TRUTH_TOKEN`). Core rejects `red.*` origins on the evidence endpoint (403).
- **Red reports to ground truth.** `attack-engine` and `vuln-scanner` post to `/truth/ingest`. `attack-engine` now guesses SSH passwords in bursts and records every action (new `ATTACK_ACTION` type) with technique, outcome and attempt count — not just successes.
- **Blue detects from evidence.** `detection-engine` rewritten: four correlation rules over victim-side evidence (brute force, login-after-failures, commands on a monitored host, web-attack indicators), each alert citing the evidence IDs that triggered it. Previously it fired on red's own `EXPLOIT_SUCCESS` report.
- **Real network sensor.** New `net-sensor` (Suricata 7) sniffs the `nebulax-br0` lab bridge with a lab ruleset (Nmap scan, SSH bursts, SQLi, traversal, XSS) and ships alerts as evidence. Management-plane traffic excluded by capture filter (found in testing: the sensor was alerting on log messages quoting attack strings). Entrypoint fails loudly if capture doesn't start (found in testing: Suricata can stay alive with a dead capture thread).
- **Truthful honeypot.** Accepts only a configured set of weak credentials; logs rejected attempts as failures and accepted ones as successes (it previously logged every attempt as a failure and then let everyone in).
- **Retired fakes.** `c2-beacon`, `apt-emulator`, `web-injector` (its attack line was `pass`), `ransomware-sim`, `password-auditor`, `ids-suricata`, `edr-agent`, `net-watchdog`, `rf-receiver` moved to the `legacy` compose profile; removed from `dev.sh` / `test_space.sh` lists.
- **Dashboard.** Red page reads ground truth via a server-side route (`/api/truth/recent`, token never reaches the browser); Fusion shows both streams with a GROUND TRUTH badge.
- **Verified end to end without Docker:** real SSH guessing + real SQLi landed only in ground truth; blue raised brute-force and SQLi alerts from evidence alone; Suricata live-captured the same attacks; benign traffic produced zero sensor alerts.
- **Tests:** core 34 → 42 (channel isolation); 20 detection-rule tests; 10 sensor tests incl. pcap replay. New CI job `blue-team-tests`; migration check expects `channel`.
- **Not yet verified:** the `net-sensor` Docker image build and host-network capture on a real Compose stack (no Docker daemon in the dev container) — first thing to check on a full `docker compose --profile full up`.

## 2026-12-02

### New direction — [docs/VISION.md](docs/VISION.md)
- **Audit finding:** five services (`c2-beacon`, `apt-emulator`, `ids-suricata`, `edr-agent`, `rf-receiver`) post random events on a timer, and blue's `detection-engine`/`net-watchdog` "detect" by reading red's own reports off `/events/recent`. Space and cyber never interact. This is why the project felt like a game.
- **Agreed direction:** an open-ended cat-and-mouse range. An adaptive red operator (goals, ATT&CK/SPARTA-tagged technique library, adversary profiles) attacks a realistic satellite operator ("Astra Dynamics"); blue detects from evidence only and takes real response actions; the director/white cell holds ground truth and scores. Four roles, four distinct scoreboards — replaces the shared DEFCON.
- **NASA cFS verified:** built (~44 s, 4 cores) and booted to `OPERATIONAL` headless in a plain Linux container, with CF, CI_LAB, TO_LAB, CS, DS, FM, HK, HS, LC, MD, SC, SCH_LAB, SBN, SAMPLE_APP loaded. Requires `fs.mqueue.msg_max=256` (default 10 causes `OS_QueueCreate errno 22`).
- **RTL-SDR plan:** V4 (or V3) + Raspberry Pi, receive-only — ADS-B GNSS-interference detection, scheduled satellite pass capture, record & replay. Pi pushes decoded events to the cloud-hosted lab.
- Old Phase 2 (DEFCON reconciliation) and Phase 3 (dashboard polish) superseded; ROADMAP/STATUS updated.

## 2026-06-12

### Project overhaul — Phase 1 (engineering foundation)
- **CI pipeline** (`.github/workflows/ci.yml`, 5 jobs): ruff lint, core-api pytest suite, Alembic migration check against a real Postgres 15 service container (fresh upgrade + idempotency + schema sanity), `docker compose config` validation for both compose files, and a full Next.js dashboard build.
- **First real test suite**: 34 tests in `services/core/tests/` covering event ingest + pydantic validation, `/events/recent` team/exclude/limit filtering, game-state scoring + every DEFCON threshold (pinned as a safety net for the Phase 2 scoring reconciliation), event retention, `orbit_computer`, and `/satellite/orbit` (happy path, 404, bad-TLE 400, multi-sat JSON-path lookup). Runs against in-memory SQLite in <1 s — no Postgres/Redis needed.
- **Bug found by the new tests, fixed**: Skyfield does not raise on malformed TLEs — it silently produces NaN coordinates, which `/satellite/orbit` would have serialized as invalid JSON and broken the dashboard. `orbit_computer.py` now validates positions and treats NaN as failure (same failure class as the 2026-05-16 Celestrak CSV bug).
- **Alembic migrations** replace `Base.metadata.create_all` at startup. Baseline revision adopts existing pre-Alembic databases (no-ops if `events` exists). Async env.py reads `DATABASE_URL` — one source of truth with `db/database.py`. Validated on fresh DBs, pre-existing DBs, and via the in-app startup path.
- **Dialect-portable persistence layer** (production behavior on Postgres unchanged): `models.py` uses `JSON().with_variant(JSONB, "postgresql")` + `sa.Uuid`; the orbit lookup uses `.as_string()` instead of Postgres-only `.astext`; the retention sweep is a portable SQLAlchemy `delete()` (extracted as testable `prune_events_older_than()`).
- **All dependencies pinned**: `requests`/`schedule` in four services, `pandas`/`scikit-learn`/`matplotlib`/`numpy` in the tracker, `numpy` exact-pinned in core. Added `services/core/requirements-dev.txt` for test tooling.
- **Lint baseline**: new root `ruff.toml` (correctness rules only: syntax errors, undefined names, unused imports); removed ~56 unused imports across the services. The codebase is ruff-clean under the enforced rules.

### Project overhaul — Phase 0 (repo hygiene & doc consolidation)
- **Removed unused root ephemeris files** `de421.bsp` and `de421.bsp.download` (~20 MB). Only `services/space-guard/tracker/de421.bsp` is referenced (`tracker/main.py:30` `load('de421.bsp')`); the root copies were unreferenced duplicates.
- **Untracked the Cesium runtime dist** under `services/dashboard/public/cesium/` (430 files, ~15 MB). These are regenerated at build from the `cesium` npm package by `Dockerfile`, `Dockerfile.dev`, and `.devcontainer/post-create.sh`, so tracking them was redundant. Added to `.gitignore`; files remain on disk and every build path still recreates them.
- **Archived the stale Dec-2025 root docs.** `NebulaX_AI_Handoff.md`, `NebulaX_Current_Status.md`, `NebulaX_Master_Plan.md`, `NebulaX_Resume_Assets.md`, `NebulaX_System_Context.md` moved to `archive/2025-12/` (kept tracked, with an index README). `docs/` is now the single canonical doc set. `Context_docs/` and the tracker ephemeris were left untouched.
- **Clarified DEFCON intent:** DEFCON is *kept*; the old "remove the game elements" note in the Dec-2025 status doc does not reflect current intent. Phase 2 will make DEFCON scoring accurate and consistent (it is currently computed in two unrelated places).

## 2026-05-16

### Fixed during validation
- **Celestrak fallback URL was returning CSV** instead of 3-line element format, causing the tracker to parse garbage (CSV header row treated as satellite name), produce NaN positions, and silently fail every TLE_UPDATE POST. Fixed `services/space-guard/tracker/main.py` to use `https://celestrak.org/NORAD/elements/gp.php?GROUP=stations&FORMAT=tle` explicitly. With this fix the tracker emits ~27 real satellites instead of 9 garbage ones, and TLE_UPDATEs reach the core API. Without Space-Track creds, this is now the working default.
- **Enabled the silenced per-satellite error print** at `services/space-guard/tracker/main.py:474` (was commented out). Errors in the telemetry loop are now visible in logs.

### Documentation system
- New `docs/README.md` is the navigation hub for the whole doc set.
- New `docs/PROJECT.md` — one-page "what this is."
- New `docs/DEVELOPMENT.md` — three run modes, profiles, env vars, ports, credentials, common workflows, troubleshooting.
- New `docs/STATUS.md` — living "where we are + in flight" doc.
- New `docs/ROADMAP.md` — replaces the Dec 2025 `NebulaX_Master_Plan.md`.
- New `docs/PROJECT_MAP.md` — folder-by-folder catalog of every directory in the repo.
- New root `CHANGELOG.md` — this file.
- Root `README.md` rewritten as a short entry point that links into `docs/`.

### Workstream A — resource overhaul
- New `infrastructure/python-base/Dockerfile` + `requirements.txt` shared across 24 Python services. Standardizes on Python 3.11-slim (drops the prior mix of 3.9-slim / 3.10-alpine / 3.10-slim-bookworm).
- New `scripts/build_base.sh` builds the base; called automatically by `dev.sh`, `inc_cycle.sh`, `inc_space.sh`.
- All 24 service Dockerfiles rewritten to `FROM nebulax-python-base:latest`. Three keep service-specific apt steps: `vuln-scanner` (nmap), `core`/`honeypot-ssh` (system deps now in base anyway).
- Dashboard Dockerfile rewritten as multi-stage (deps → builder → runtime); `Dockerfile.dev` preserved for hot-reload-in-Docker; `docker-compose.dev.yml` override added.
- New `minimal` Compose profile (postgres, redis, core-api, dashboard, space-tracker, ground-station) — six containers, the canonical "just show me satellites" mode.
- New `dev.sh` is the canonical hybrid-dev entry point (`dev_hybrid.sh` preserved for back-compat).
- `services/core/main.py` gained a background `retention_loop` task: deletes events older than `EVENT_RETENTION_DAYS` (default 7) every 6 hours. Set `EVENT_RETENTION_DAYS=0` to disable.
- `.dockerignore` added to all 24 Python service dirs + dashboard.
- `inc_space.sh` now uses the `minimal` profile.

### Workstream B — 3D globe fix (`/space`)
- `services/dashboard/src/pages/space.js`: replaced `setSatellites(prev => ({...prev, ...new}))` merge with replace. This is the single highest-leverage fix — stops ghost satellites from accumulating after the tracker drops them.
- Removed the `DEBUG-SAT-1` fallback satellite that used to be injected on fetch failure (masked real errors).
- Orbit fetch now skips satellites with `MISSING` TLE before issuing the request, distinguishes 404 from network errors, and surfaces the failure as an `⚠ ORBIT: <reason>` indicator in the selected-sat panel.
- Polling rate slowed from 2 s → 5 s (tracker emits once per minute anyway; faster polling created noise without value).
- Cesium Ion token in `_app.js` now reads `NEXT_PUBLIC_CESIUM_ION_TOKEN` env var, falling back to the bundled local-dev token.
- `next.config.js` `reactStrictMode: false` now has a code comment explaining why (Cesium Viewer cannot survive React 18's double-invoke).

### Workstream D — polish bugs
- `services/core/schemas.py`: added missing `EventType` members that services were already publishing: `AUTH_SUCCESS`, `RANSOM_NOTE`, `FILE_ENCRYPTED`, `FORENSIC_CASE`, `FINGERPRINT_UPDATE`, `INFO`. Previously these would 422 at `/events/ingest`.
- `services/space-guard/tracker/main.py`: now reads `SPACETRACK_USER`/`SPACETRACK_PASS` (documented names) with `ST_USER`/`ST_PASS` as fallback aliases.
- `services/core/main.py`: re-enabled the Redis orbit cache (1-hour TTL keyed by sat name); logs cache HIT/MISS.
- `services/core/db/database.py`: SQLAlchemy `echo` now reads `SQL_ECHO` env var; defaults off.
- `services/core/main.py`: CORS `allow_origins` now reads `CORS_ORIGINS` (default `http://localhost:3000`); `*` allowed for lab use.
- `services/space-guard/tracker/war_detector/submodules/geo.py`: inline comment documents that LUCH/OLYMP name-matching is a placeholder; real longitude-drift tracking is on ROADMAP.

### Notes
- Two cleanup items intentionally deferred pending explicit user OK: deletion of the unreferenced root `de421.bsp` (16 MB) and `de421.bsp.download` (3 MB), and deletion/archival of `two.md` and the Dec 2025 root `NebulaX_*.md` files.
- Plan file: `~/.claude/plans/snazzy-weaving-wigderson.md`.
