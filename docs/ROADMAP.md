# Where we're going

> [← docs index](README.md)

Replaces `NebulaX_Master_Plan.md` (Dec 2025). Loose buckets, not a Gantt chart — the project is a portfolio piece, not a team backlog.

## Short term (next 1–2 sessions)

> **Direction changed 2026-12-02 — see [VISION.md](VISION.md).** The build order there supersedes the old Phase 2 (DEFCON reconciliation) and Phase 3 (dashboard polish).

- **Build step 4 — ongoing.** OSINT ingestion landed: real satellite TLEs (CelesTrak), CVEs (NVD), threat-intel IOCs (abuse.ch), each live-with-cached-fallback.  Done: adversary kill-chain + profiles, blue containment, director timeline/after-action, receive-only RF replay (hardware-ready). Pending **your hardware**: wire the RTL-SDR Blog V4 + Raspberry Pi into `rf-ingest` for live ADS-B GPS-interference and real satellite-pass capture (replace replay with the Pi feed). Further techniques/responses can be added incrementally.
- **Smoke-test the resource overhaul end-to-end.** Build the shared base, build every service against it, confirm nothing regressed. Concretely: `./scripts/build_base.sh && docker compose --profile full build && docker compose --profile minimal up` should yield a working `/space` with country-attributed satellites.

> Done in build step 3 + laptop fit (2026-12-03): four-role `/scores` and per-role dashboards (one fused DEFCON), lightweight spacecraft simulator, lean `scenario` profile, `docs/RUNNING.md`.
> Done in build step 2 (2026-12-02): Astra-1 on real NASA cFS (pinned, containerized), mission control (CCSDS commanding, telemetry decode, real orbit + contact windows, unauthorized-command detection), red command-link attack, CI boots the real flight software.
> Done in build step 1 (2026-12-02): evidence vs. ground-truth streams, red → ground truth, evidence-only blue sentinel, Suricata `net-sensor` with pcap-replay CI, truthful honeypot, fakes retired to `legacy`.
> Done in Phase 0 (2026-06-12): removed unused root `de421.bsp`/`.download`, untracked the regenerated Cesium dist, archived the Dec-2025 root docs to `archive/2025-12/`.
> Done in Phase 1 (2026-06-12): GitHub Actions CI, 34-test core-api pytest suite, Alembic migrations, fully pinned requirements, ruff lint baseline. See [../TESTING.md](../TESTING.md).

## Medium term

- **Replace GEOSentinel name-match with real drift tracking.** Currently `services/space-guard/tracker/war_detector/submodules/geo.py:27` only flags satellites whose name contains `LUCH` or `OLYMP`. A real implementation would track longitude across cycles and flag sats that drift past stationkeeping thresholds.
- **Wire `services/ai-engine/`.** Both `soc_analyst/` and `scenario_gen/` are empty. Concrete first step would be `soc_analyst`: a polling service that batches recent `THREAT_DETECTED` events, sends them to the Anthropic API (with prompt caching, batch where it fits), and writes back a summarized `INFO` event with triage suggestions.
- **Real GNSS data.** `services/space-guard/tracker/war_detector/submodules/gnss.py` currently simulates jamming probabilistically across documented hotspots. Either scrape GPSJam.org map tiles or integrate ADS-B Exchange data.
- **End-to-end Playwright test** for `/space` — open page, wait for satellites, click one, confirm orbit polyline renders. Catches the kinds of regressions Workstream B addressed.

## Long term

- **Real RF decoding via RTL-SDR.** `services/space-guard/rf-receiver/` currently emits random RF events on a 10-second timer. With actual hardware, capture and decode telemetry.
- **Full Active Directory simulation** in the target environment to replace the synthetic `identity-manager` generator.
- **CDM (Conjunction Data Message) and decay-prediction ingestion** from Space-Track — adjacent to OrbitGuard's existing TLE pipeline.
- **MkDocs (Material) site** on top of `docs/` if the project ever wants a browsable public docs page. Not needed for the portfolio use case.

## Explicitly out of scope

- Production hardening of intentionally-vulnerable services (target-web SQL injection, ground-sim hardcoded creds, honeypot accepting all auth). They're meant to be exploitable.
- Multi-host orchestration (Kubernetes, Swarm). Single-machine Docker Compose is the design.
- A real cyber-physical effect: the simulation does not actually attack real satellites or networks.
