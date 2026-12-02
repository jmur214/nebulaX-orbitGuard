# NebulaX // OrbitGuard — Vision

> [← docs index](README.md)
>
> **Status:** agreed direction, 2026-12-02. This is the project's north star. [ROADMAP.md](ROADMAP.md) tracks the build order; [STATUS.md](STATUS.md) tracks where we are.

**One line:** a cyber range where an adaptive adversary attacks a realistic satellite operator, the defenders have to find and stop it from evidence alone, and every move can ripple from the IT network into real orbit and real radio.

---

## Why the change

An audit of the services (2026-12) found three things that made the project feel like a game:

1. **Most attacks and detections were random.** `c2-beacon`, `apt-emulator`, `ids-suricata`, `edr-agent`, and `rf-receiver` posted random events on a timer. Nothing happened on the network.
2. **Blue "detected" by reading red's own reports.** `detection-engine` and `net-watchdog` read `/events/recent`, the same feed red posts its successes to. Real attackers don't announce themselves.
3. **Space and cyber never touched.** No attack could affect a satellite, and nothing in orbit affected the network.

The real pieces we build on: SSH brute-forcing against a real Paramiko honeypot, real nmap scanning, real SQL injection against a deliberately vulnerable web app, a deliberately weak ground-station login, live NORAD orbital data with SGP4 propagation, and the War Detector.

---

## The world

**Astra Dynamics** is a small company operating an Earth-imaging satellite. Its mission: collect imagery and downlink it during real passes over its ground station, then deliver it to customers.

The attack surface follows the standard four-segment model of a space system:

| Segment | In the lab |
|---|---|
| **Ground** | Corporate IT (identity/directory, email, file server, VPN), mission control, mission planning |
| **Link** | The radio uplink/downlink — simulated in the lab, grounded in real RF via the RTL-SDR |
| **Space** | The satellite itself, running NASA's open-source flight software (cFS) |
| **User** | Customer terminals that receive imagery |

---

## The core rule: what happened vs. what was seen

- **Red actually does things** inside the isolated lab, and every action is also written to a private **ground-truth log** that blue cannot read.
- **Blue only sees evidence** — network traffic from real sensors, server and auth logs, endpoint activity, satellite telemetry — and must find the attack itself.
- **The director (white cell)** holds ground truth and compares it to what each side observed. Real exercises are run this way.

The event bus is split accordingly: a **telemetry/evidence** stream any defender can consume, and a **ground-truth** stream only the director and scoring can see.

---

## Four roles, four scoreboards

| Role | Scoreboard |
|---|---|
| **Red** (adversary) | Objectives completed, furthest stage reached, time-to-objective, stealth (% of actions never detected), techniques used (MITRE ATT&CK, SPARTA for space) |
| **Blue** (SOC) | Mean time to detect, mean time to contain, detection coverage (% of red actions caught, vs. ground truth), false-positive rate, systems lost |
| **Space Ops** | Spacecraft health (telemetry), command authenticity (every command checked against the approved plan), RF link quality, live orbital threats (close approaches, unexpected maneuvers) |
| **Director** | Mission impact in real units (passes missed, imagery lost, customers affected), the fused threat condition (this is where the DEFCON-style level lives), cross-domain timeline, after-action report |

No two roles share a number. This replaces the single red-vs-blue tug-of-war bar and resolves the two-DEFCON conflict.

---

## Cat and mouse, not scripts

There is no fixed list of scenarios. Each side is an agent that reacts to the other.

**Red — an adversary that decides.**
- Has a **goal** (e.g. disrupt the imaging mission, steal imagery, take customers offline).
- Draws from a **technique library**, each technique tagged with its ATT&CK/SPARTA category, its preconditions, and what it reveals or changes.
- **Plans its next move** from what it has learned so far, and **adapts** when blocked.
- Runs under an **adversary profile** that shapes behavior — e.g. a noisy, fast opportunist vs. a patient, quiet state-level actor.
- Pattern reference: MITRE Caldera (open-source adversary emulation).

**Blue — defenders that act.**
- **Sensors** collect evidence; **detection rules** turn evidence into alerts.
- **Response actions change the lab for real:** block an address, disable an account, isolate a host, rotate credentials, restore from backup, harden a service.
- Runs **automatically**, or **a human plays blue from the dashboard**.

**The environment remembers and varies.**
- Every move by either side changes the state of the Astra Dynamics network, so no two runs play out the same.
- Environment generation at startup varies which weaknesses exist and how things are laid out, so red cannot memorize one path.

**Space stays live.** Real orbital data and (when connected) real RF run continuously. Some red goals have space effects; Space Ops has its own responses (reject unplanned commands, put the satellite in safe mode, re-plan passes).

**The director runs the exercise:** start/pause, difficulty, adversary profile, injected events (e.g. simulated interference), and scoring.

### Example campaigns (illustrative, not a menu)

- **Unauthorized commanding** *(core loop built 2026-12-02)* — red reaches Astra-1's command port and sends an unauthorized command; mission control detects it as an unexplained jump in the spacecraft's command counter, without ever seeing red's packet. The signature cross-domain moment: the director's timeline links a ground-network intrusion to an unplanned spacecraft command.
- **Customer terminal outage** — inspired by the Feb 2022 Viasat KA-SAT incident, where the satellite was untouched but customer modems were knocked offline via the ground segment.
- **Ransomware vs. a real pass** — the mission-planning system is encrypted shortly before a real upcoming pass; recovery is a race against orbital mechanics, and the cost is measured in passes missed.
- **Interference as a distraction** — simulated link interference (never real transmission) draws attention while the real activity happens elsewhere.

---

## Tool belts: capabilities, not containers

The tool belts grow large, but each tool is a **plugin**, not a container:

- **Red operator:** one service, a growing library of technique plugins that it can chain.
- **Blue:** a growing library of detection rules and response actions.

Where **more services** is right — systems that add real things to attack and defend:

- **Environment:** identity/directory, email, file server, VPN gateway, mission control, mission planning, the cFS satellite, customer terminals (plus the existing web app and honeypot).
- **Sensors:** network monitoring (Suricata/Zeek), log collection, endpoint monitoring.

Retired: the five random-event generators listed above. They add noise and teach the wrong lesson.

---

## The space segment

### NASA cFS — verified 2026-12-02

The cFS bundle (`github.com/nasa/cFS`) was built and booted headless in a plain Linux container:

- Build: `make native_std.prep && make native_std.install` — **~44 s on 4 cores**.
- Boot: `core-cpu1` reached **`CFE_ES_Main entering OPERATIONAL state`**.
- Apps loaded: `CF` (file delivery), `CI_LAB` (command ingest, UDP 1234), `TO_LAB` (telemetry out), `CS` (checksums), `DS` (data storage), `FM` (file manager), `HK` (housekeeping), `HS` (health & safety), `LC` (limit checker), `MD` (memory dwell), `SC` (stored commands), `SCH_LAB` (scheduler), `SBN`, `SAMPLE_APP`.
- **Requirement:** the POSIX message-queue limit must be raised (`fs.mqueue.msg_max=256`; the Linux default of 10 makes boot fail with `OS_QueueCreate ... errno = 22`). In Docker Compose: `sysctls: { fs.mqueue.msg_max: 256 }`.

Why it matters: these are real flight-software components used on real missions. The lab command interface (`CI_LAB`) has no command authentication by default — adding it is a natural Space Ops/blue hardening move. Onboard apps like `HS` and `LC` give Space Ops real onboard defenses to configure.

The cFS satellite's orbit is tied to a real TLE so its passes over the ground station are real passes.

### Live orbital data (existing)

NORAD TLEs → SGP4 → country attribution → War Detector continue as the always-on Space Ops picture.

---

## RF: the RTL-SDR (receive-only)

**Hardware:** RTL-SDR Blog **V4** (possibly V3), plus an antenna and a Raspberry Pi (arriving). The V4 needs the RTL-SDR Blog driver build; that driver also supports the V3, so we standardize on it.

**Capabilities, in build order:**

1. **GNSS-interference detection from aircraft (1090 MHz ADS-B).** Aircraft broadcast how much they trust their GPS position; clusters of degraded reports indicate interference — the method GPSJam.org uses. Live, local, real.
2. **Satellite pass capture.** The tracker predicts a pass; the SDR records on schedule; the system checks the signal appeared when and where orbital math predicted, including Doppler. Candidate targets: Meteor-M2 weather satellites (137 MHz), ISS packet radio (145.825 MHz).
3. **Record & replay.** Real captures are recorded once and replayable, so the lab works for anyone without the hardware — important for portfolio reviewers.

**Topology (lab in the cloud, radio at home):** the Pi decodes locally (e.g. readsb for ADS-B, a scheduled pass recorder) and pushes **small decoded events and short recordings** to the lab over outbound HTTPS — not raw IQ streams, which are too heavy for a home uplink.

**Legal:** receive only. Nothing in this project transmits. All jamming/interference in exercises is simulated.

---

## Where it runs

The lab runs **in the cloud** so it doesn't depend on a local machine:

- **GitHub Codespaces** — the repo already has a devcontainer. Good for development and demos; uses the account's monthly Codespaces allowance.
- **A small cloud VM** — for longer always-on runs.

Reference point: the cFS build/boot above ran on a 4-core / 16 GB Linux container.

---

## Build order

1. **Realism foundation** — split ground truth vs. evidence; real sensors on the lab network; blue detects from evidence only; retire the random generators.
2. **cFS satellite + mission control** in the cloud lab, orbit tied to a real TLE.
3. **Red operator v1** (goal, technique library, planner, profiles) + **blue response actions** — the first full cat-and-mouse loop, playable end to end across all four views.
4. **Role dashboards + scoring** per the table above, plus after-action reports.
5. **RTL-SDR** — ADS-B interference first, then pass capture, record & replay.
6. **Grow the world** — more environment systems, more techniques, more detections, more responses.

Phase 0 (repo hygiene) and Phase 1 (CI, tests, migrations, pinned deps) from 2026-06 remain the foundation; the earlier "Phase 2 DEFCON reconciliation" and "Phase 3 dashboard polish" are superseded by this document.
