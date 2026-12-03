# What this project is

> [← docs index](README.md)

NebulaX is a **cyber-physical fusion range**: a containerized simulation of a defense-contractor environment ("Astra Dynamics") under coordinated attack across both terrestrial and space domains. It exists to demonstrate, in working code, that orbital telemetry and cyber threat data can be fused into one operational picture.

The centerpiece is **OrbitGuard** — the space-domain stack:

- Ingests live NORAD TLEs from Space-Track (Celestrak fallback)
- Propagates orbits with Skyfield SGP4 from a Chicago ground station
- Trains a scikit-learn `RandomForestClassifier` on live orbital parameters (inclination + apogee) against SATCAT ground truth to attribute each satellite to a nation-state
- Runs a six-module **Space War Detector** every cycle (Maneuver, Proximity, Debris, GNSS, Launch, GEO) that fuses into a 0–100 escalation score and a DEFCON 1–5 level
- Surfaces all of it on a 3D Cesium globe with click-to-orbit polylines

Around OrbitGuard runs a full **four-role exercise**:

- **Red** is an adaptive adversary (kill chain + profiles) that works ground targets and can reach the satellite's command link.
- **Blue** detects from *evidence only* — it never sees what red actually did — and **contains** the attacker for real (blocking the source, which the targets enforce).
- **Space Ops** runs Astra-1 on **real NASA cFS flight software** (or a faithful simulator), commands it over CCSDS, flies a real orbit, and catches **unauthorized commands from telemetry alone** — the cyber→space thesis.
- **The Director** (white cell) holds both streams and grades everyone: a cross-domain timeline, an after-action report, and one fused DEFCON.

The core rule is the separation of **ground truth** (what red did, private) from **evidence** (what defenders observed). Every service publishes structured `UniversalEvent` JSON to a single FastAPI core (PostgreSQL/JSONB), read by a Next.js dashboard with a per-role view. Runs on a laptop (lean `scenario` profile or a no-Docker demo) or in full with real cFS. See [RUNNING.md](RUNNING.md).

## Who it's for

Built solo by Jackson Murphy as a portfolio piece for security-engineering / space-cyber roles. Optimized for:

1. **Demonstrating breadth** — orbital mechanics + ML + Docker microservices + Next.js/Cesium + adversary emulation in one repo
2. **Showing the fusion thesis** — a ground-network intrusion that produces a physical effect in orbit (an unauthorized spacecraft command), caught and graded across all four roles

## What it explicitly is *not*

- Production software. The vulnerable services are *meant* to be exploited; do not deploy.
- A research framework. The War Detector heuristics are illustrative, not validated.
- A doc collection or tutorial. The code is the contract; docs (these and others) describe what the code is, not what it should be.

## Quick mental model

```
                     ┌──────────────────────┐
                     │  Cesium 3D Dashboard │  (Next.js, port 3000)
                     └──────────┬───────────┘
                                │ polls /events/recent
                     ┌──────────▼───────────┐
                     │   Core API (FastAPI) │  (port 8000)
                     │   /events/ingest     │
                     └──────┬──────┬────────┘
              ┌─────────────┘      └──────────────┐
       ┌──────▼──────┐                     ┌──────▼──────┐
       │ PostgreSQL  │                     │   Redis     │
       │ (events     │                     │ (orbit      │
       │  JSONB)     │                     │  cache)     │
       └─────────────┘                     └─────────────┘
              ▲                                   ▲
              │   POST UniversalEvent JSON        │
   ┌──────────┴───────────────┬───────────────────┴────────┐
   │                          │                            │
┌──▼──────┐ ┌────────┐ ┌──────▼──┐ ┌──────────┐ ┌─────────▼──┐
│ Space   │ │ Red    │ │ Blue    │ │ Target   │ │ Intel/GRC  │
│ Tracker │ │ Team   │ │ Team    │ │ Services │ │ Generators │
│ + War   │ │ (7)    │ │ (6)     │ │ (3)      │ │ (4)        │
│ Detect  │ │        │ │         │ │          │ │            │
└─────────┘ └────────┘ └─────────┘ └──────────┘ └────────────┘
```

For the full topology and event schema, read [ARCHITECTURE.md](ARCHITECTURE.md). For per-service detail, read [PROJECT_MAP.md](PROJECT_MAP.md) or [SERVICES.md](SERVICES.md). For the space domain in depth, read [ORBITGUARD.md](ORBITGUARD.md).
