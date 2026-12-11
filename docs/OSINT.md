# OSINT ingestion — real data in, both demo and tool

> [← docs index](README.md)

NebulaX ingests real open-source intelligence so it works as a genuine tool,
not only a scripted demo. Every feed follows the same pattern, which is what
makes it reliable:

> **Live when it can, cached when it can't — never empty.**
> Each connector fetches live data and, if the source is unreachable (offline,
> rate limit, DNS, a blocked network), falls back to a bundled real sample so
> the picture is always populated. The parsers are pure and unit-tested against
> the real response formats, so live and cached data are handled identically.
>
> The bundled samples are **real snapshots** of each source (taken 2026-12-07),
> not hand-written stand-ins: 155 CelesTrak TLEs, 125 NVD records with their
> EPSS scores and KEV entries, NOAA Kp history, the Launch Library manifest and
> the Feodo blocklist, plus the CelesTrak SATCAT records for the catalog.

## Feeds

| Data | Service | Source (live) | Key? | Event |
|---|---|---|---|---|
| **Satellites** | `space-guard/sat-feed` | [CelesTrak](https://celestrak.org) TLEs (`GROUP=visual` by default) | no | `TLE_UPDATE` (positioned) |
| **Vulnerabilities** | `intel/cve-feeder` | [NVD CVE 2.0 API](https://nvd.nist.gov/developers/vulnerabilities) | optional (`NVD_API_KEY` raises the rate limit) | `VULN_REPORT` |
| **Threat intel (IOCs)** | `intel/ioc-manager` | [abuse.ch Feodo Tracker](https://feodotracker.abuse.ch) botnet C2 IPs; [ThreatFox](https://threatfox.abuse.ch) with a free `THREATFOX_API_KEY` | no (Feodo) / free key (ThreatFox) | `IOC_REPORT` |
| **GNSS interference / RF** | `space-guard/rf-ingest` | RTL-SDR feed or recorded captures (GPSJam-style ADS-B) | no | `GNSS_INTERFERENCE`, `SATELLITE_PASS_RF` |
| **CVE exploitation enrichment** | `intel/cve-feeder` | [CISA KEV](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) (actively exploited) + [FIRST EPSS](https://www.first.org/epss/) (exploit probability) | no | enriches `VULN_REPORT` (`kev`, `kev_ransomware`, `epss`) |
| **Space SA** | `space-guard/space-intel` | [Launch Library 2](https://thespacedevs.com) launches; [NOAA SWPC](https://www.swpc.noaa.gov) planetary K-index; optional external CDM feed (`CONJUNCTION_URL`) | no | `LAUNCH_UPCOMING`, `SPACE_WEATHER` (`CONJUNCTION` only with a feed) |
| **Ownership** | `space-guard/sat-feed` | [CelesTrak SATCAT](https://celestrak.org/satcat/) (owner, object type, launch date/site, radar cross-section) | no | enriches `TLE_UPDATE` |
| **Close approaches** | `space-guard/sat-feed` | **computed**: SGP4 screening of the tracked catalog (see below) | — | `CONJUNCTION` |

The heavy `space-guard/space-tracker` is the richer satellite path (live TLEs +
ML country attribution + the six-module war detector); `sat-feed` is the lean,
always-works alternative used in the `scenario` profile.

## The OSINT console — surface 02

The platform has **two surfaces over one event bus**: the wargame *Range* and a
standalone **OSINT console** (`/osint` in the dashboard, open, no login). It
reads the intel subset of events and gives current space + cyber situational
awareness independent of any exercise, so the same system is a demo *and* a
real analyst tool.

| View | What it's for |
|---|---|
| **Briefing** | The first screen. An overall posture (Nominal → Severe) with the reason, a ranked *needs attention* queue across space and cyber, feed health (live / cached / stale / no data), and CVE exposure per asset you run. |
| **Orbit** | A live globe: every catalog object propagated with SGP4 in the browser from its CelesTrak TLE, the real day/night terminator, close approaches pulsing. Click an object for its orbit track and elements. |
| **Vulnerabilities** | CVEs ranked by CISA KEV, then FIRST EPSS, then CVSS; filter by *in your stack*, *actively exploited*, *space segment*, *ground segment*. |
| **Threat indicators** | Botnet C2 servers with status, hosting ASN, first/last seen. |
| **Space environment** | NOAA K-index history against the storm threshold, the launch manifest, screened conjunctions. |
| **Watchlist** | Watch a satellite, IP, CVE or keyword; matches show up here and in the briefing. |
| **Frameworks** | Observed adversary techniques mapped onto SPARTA via an ATT&CK crosswalk (fills from Range activity). |

Every satellite, CVE, indicator, asset and launch opens a dossier (orbital
elements and TLE; CVSS vector, KEV date and ransomware use; ASN and hostname)
with links out to the source. Press `/` to search everything.

**Your stack.** `DEFAULT_INVENTORY` in `services/core/osint.py` lists what Astra
Dynamics runs (NASA cFS on Astra-1, OpenSSH, PostgreSQL, Apache httpd, Linux).
CVEs naming those products are flagged and grouped per asset in the briefing.
Matching is by product, not version, so the console says *confirm which apply*
rather than claiming each CVE is exploitable here.

**Segments.** Each CVE is tagged *space segment* (flight software, space-link
crypto, mission control: cFS, CryptoLib, Yamcs, OpenC3 COSMOS, Open MCT…),
*ground segment* (VPNs, SSH, web servers, SCADA…) or *general IT*.

### Conjunction screening

OrbitGuard screens its own catalog instead of relying on sample data.
`services/space-guard/sat-feed/screening.py` propagates every object with SGP4
(vectorised, C-accelerated `sgp4`) over the next 72 h at 60 s steps, drops pairs
whose perigee/apogee bands can't meet, then refines every candidate minimum to
the time of closest approach at sub-second resolution. Each encounter carries
the miss distance, relative speed, altitude and the miss vector in the
primary's radial / in-track / cross-track frame. About 160 objects screen in
~4 s. Every encounter involving our own satellite is published, plus the
closest catalog-wide ones under 10 km.

This is screening on public TLEs, the way CelesTrak SOCRATES works, not a CDM:
TLE positions carry ~1 km error at epoch and drift a few km a day, and there's
no covariance, so no collision probability is claimed. TCAs keep millisecond
precision; at ~15 km/s a one-second rounding moves the pair 15 km apart.

**Astra-1** (the Range's satellite, NORAD 99001) has its own physically valid
element set: sun-synchronous, ~835 km, 98.75°, in the most congested LEO
shell. It is the same element set mission control flies (a test keeps the two
copies identical), it appears on the globe in amber, and its close
approaches drive the posture. Everyone else's near misses are summarised.

**Encounter replay.** Any close approach opens on the Orbit view with both
orbits drawn, a live separation readout and a countdown to TCA; replay from
T−5 min at 10× or freeze at TCA. The globe's time bar scrubs 24 h back to
72 h ahead at 1×–600×. Browser (satellite.js) and screener (Python sgp4) agree
on the miss distance to within metres.

### Pass planner (RTL-SDR)

The Pass planner lists every pass in the next 48 h over a ground station (the
Range's Madrid station, Svalbard, or your own coordinates, kept in the
browser) for satellites a receive-only RTL-SDR can hear: ISS (145.800 FM,
145.825 APRS, 437.800 repeater), Meteor-M2 3/4 (137.900 LRPT), SO-50 (436.795
FM), plus Astra-1. Each pass has rise/set direction, maximum elevation, a sky
plot, peak Doppler shift per downlink and an antenna suggestion. Computed in
the browser with SGP4 from the same TLEs.

### Static preview

`scripts/osint_preview/build.sh` renders the console to one offline HTML file
from the **real components**: it runs the bundled feed samples through the real
feeder parsers and core aggregation (`snapshot.py`), bundles `OsintApp` with
esbuild and compiles the same Tailwind config. Handy for showing the tool
without running the platform; CI runs the snapshot step on every push.

### The `/osint` API (core)

All pure aggregation over the event store (`services/core/osint.py`), unit-tested
without a DB:

| Endpoint | What |
|---|---|
| `GET /osint/briefing` | posture, ranked attention queue, feed health, Kp history, inventory |
| `GET /osint/overview` | headline tiles (satellites, cyber, RF, space SA) |
| `GET /osint/satellites?q=&country=` | catalog with TLE, object class and orbital elements |
| `GET /osint/cves?kev_only=` | CVEs, actively-exploited and high-EPSS first, with segment + exposure |
| `GET /osint/iocs` | current threat indicators |
| `GET /osint/space` | conjunctions (closest first), launches, space weather |
| `GET /osint/risk` | per-satellite risk: conjunction × environment |
| `GET /osint/lookup?indicator=` | reputation across IOCs / satellites / CVEs |
| `GET /osint/frameworks` | SPARTA (space) × MITRE ATT&CK coverage |
| `GET /osint/watchlist` (+ `POST`, `DELETE /{id}`, `GET /hits`) | analyst watches + alerts |
| `GET /osint/report?format=html\|md\|json` | exportable situational-awareness report |

### Fusion & risk

`/osint/risk` is the fusion layer: it scores each satellite from its closest
conjunction (≤1 km, ≤5 km, ≤25 km) and raises every satellite by a shared
*environmental* factor — geomagnetic storm (NOAA Kp ≥ 5), GNSS interference, and
the count of **actively-exploited ground-segment CVEs** (KEV CVEs whose text
matches common ground-segment IT: OpenSSH, VPN appliances, Apache, SCADA, GPSD,
…). That ties the cyber feeds to the space picture: a KEV in the ground segment
during a storm lifts the whole constellation's risk.

### Watchlists + alerting

Add a watch (`satellite` / `ip` / `cve` / `keyword`); `/osint/watchlist/hits`
matches it against current intel and returns severity-ranked alerts with a
reason — a close approach to a watched satellite, a watched IP seen in the IOC
feed, a watched CVE going KEV. In-memory, like the containment blocklist, so a
lab resets cleanly.

### Report export

`/osint/report` renders the current picture as a single shareable document:
`html` (a clean, print-friendly browser view — the dashboard's **Export Report**
button), `md` (Markdown for tickets/notes), or `json` (machine-readable). Built
by `services/core/report.py`, HTML-escaped and self-contained.

## Satellites and the globe

`sat-feed` pulls a CelesTrak group, propagates each TLE to a live sub-point with
Skyfield, and emits positioned `TLE_UPDATE` events that the 3D globe plots.
`CELESTRAK_GROUP` picks the set (`visual` ≈ 160 bright named objects, also
`stations`, `active`, `starlink`, `weather`, …). Offline it uses the bundled
real TLE set, so the globe is populated either way. This is the data-side of the
same reliability fix applied to the globe's imagery.

## Enabling live feeds

- **Local / laptop:** just works — your machine has internet.
- **In a cloud environment** (Codespaces / Claude Code on the web): the OSINT
  hosts must be on the environment's network allowlist —
  `celestrak.org`, `services.nvd.nist.gov`, `feodotracker.abuse.ch`,
  `threatfox-api.abuse.ch`, `www.cisa.gov`, `api.first.org`,
  `ll.thespacedevs.com`, `services.swpc.noaa.gov`. A per-repo environment with
  these is the clean way; otherwise the connectors run on cached data.
- **API keys** (optional) go in the environment, never the repo: `NVD_API_KEY`,
  `THREATFOX_API_KEY`.

## Config

| Var | Default | Service |
|---|---|---|
| `CELESTRAK_GROUP` | `visual` | sat-feed — which satellite set to track |
| `MAX_SATS` | `120` | sat-feed — cap for a readable globe |
| `NVD_API_KEY` | _(unset)_ | cve-feeder — optional, higher NVD rate limit |
| `THREATFOX_API_KEY` | _(unset)_ | ioc-manager — use ThreatFox instead of Feodo |
| `SPACE_INTEL_REFRESH_MIN` | `60` | space-intel — launches/weather/conjunction refresh |
| `CONJUNCTION_URL` | _(unset)_ | space-intel — optional external CDM feed (otherwise screening only) |
| `OWN_ASSETS` | `ASTRA-1` | sat-feed — satellites whose encounters are always published |
| `SCREEN_HORIZON_H` / `SCREEN_THRESHOLD_KM` | `72` / `25` | sat-feed — screening window and report threshold |
| `SCREEN_EVERY_MIN` | `60` | sat-feed — how often the catalog is re-screened |
| `RF_CATNRS` | `25544,57166,59051,27607` | sat-feed — always-tracked receivable satellites |

## Legal / ToS

All sources are public OSINT used within their terms: CelesTrak and NVD are open
feeds; abuse.ch feeds are free for non-commercial research. The feeds are
**read-only** — nothing here contacts or probes the indicators it ingests.
