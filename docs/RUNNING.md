# Running NebulaX (and keeping it laptop-friendly)

> [← docs index](README.md)

NebulaX is ~20 containerized services, but you rarely run all of them. Pick the
mode that fits your machine. All three show real quality; they differ in how
much disk, memory, and build time they ask for.

## Three ways to run

| Mode | Command | Containers | What you get | Cost |
|---|---|---|---|---|
| **Demo (fastest look, no Docker)** | `./scripts/demo-local.sh` | local Python processes | The whole cat-and-mouse end to end, then prints the four scoreboards + after-action report | Lowest (no Docker, no images) |
| **Hybrid (recommended for a laptop)** | `./dev.sh` | backend in Docker, dashboard on host | Everything, with the heavy dashboard running natively (no 2 GB container) and hot reload | Lowest memory |
| **Scenario (lean, all-Docker)** | `./scripts/run-scenario.sh` | ~10 | The full red → blue → space story end-to-end, with the **spacecraft simulator** (no cFS build). Blue detects from logs — no host-networking. | ~2.5–3 GB disk, ~4 GB RAM |
| **Full (beefy machine)** | `docker compose --profile full up` | ~20 | Everything in Docker, including **real NASA cFS** flight software and the ML satellite tracker | ~6–7 GB disk, ~8 GB RAM |

Open <http://localhost:3000>. The root chooses between the two surfaces:
**The Range** (the wargame — `/range` → `/red`, `/blue`, `/space`, `/fusion`) and
the **OSINT Tool** (`/osint` — the standalone space + cyber situational-awareness
console, open, no login).
Mission control: <http://localhost:8001/status>. Scores: <http://localhost:8000/scores>.

> The OSINT tool needs its feeders running to show data. The `scenario` and
> `full` profiles include them; with `./dev.sh`, add `--osint`
> (`./dev.sh --auto-dashboard --osint`). The feeders are live-when-reachable and
> cached-when-not, so the tool populates within a minute or two either way.

## The spacecraft: simulator vs. real cFS

The space scenario (commanding, telemetry, the unauthorized-command detection)
runs against either:

- **`spacecraft-sim`** (scenario / space profiles) — a tiny Python stand-in that
  speaks the **same CCSDS protocol** as the flight software. ~10 MB image, no
  build step. The attack-detection scenario is **identical**; only the
  flight-software internals are simulated.
- **`spacecraft`** (full profile) — the **real NASA cFS** flight software, built
  from source. Authentic, but the build clones cFS and takes a few minutes and
  a few hundred MB.

They share the `nebulax-spacecraft` network alias, so nothing else changes.
Use one or the other, not both at once.

> **Why no Suricata in the lean profile?** The network IDS sniffs the Docker
> bridge via Linux host networking, which is fragile on Docker Desktop for Mac.
> The lean `scenario` uses the evidence-correlation detector (blue-sentinel)
> instead — pure HTTP, identical everywhere. Suricata's `net-sensor` is in the
> `full` and `blue` profiles.

## Disk is tight?

- Prefer `./dev.sh` or the **scenario** profile — both skip the cFS build.
- The single biggest build is **cFS** (full profile only). If you don't need the
  real flight software, don't run `full`.
- Reclaim space after stopping:
  ```bash
  docker compose down                 # stop + remove containers
  docker image prune -f               # remove dangling images
  docker builder prune -f             # remove build cache (this is the big one)
  ```
- The old random-event services and the ML tracker are **not** in the lean
  profiles, so you don't pull their dependencies unless you ask for `full`.

## Memory: don't let it thrash

Every containerized service in the lean profiles has a memory limit, so the
scenario can't balloon past ~3.9 GB. In **Docker Desktop → Settings →
Resources**, give the VM at least **4 GB** (6 GB is comfortable). If a container
is killed with `OOMKilled`, raise that number rather than lowering the limits
(a too-low limit is itself what causes the kill).

## Build time

- `./scripts/build_base.sh` builds the shared Python base **once**; every Python
  service reuses it.
- The dashboard build (Next.js + Cesium) is the slow step (~1–2 min) — the
  hybrid `./dev.sh` path avoids rebuilding it by running it on the host.
- cFS (full only) adds a few minutes the first time.

## Showing the OSINT console without running anything

`scripts/osint_preview/build.sh` writes `osint-preview.html`: the real console
components, fed by the bundled real feed data, in one offline file you can open
in any browser. It needs Python with `skyfield` and the dashboard's
`node_modules` (`cd services/dashboard && npm ci`).
