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

## Feeds

| Data | Service | Source (live) | Key? | Event |
|---|---|---|---|---|
| **Satellites** | `space-guard/sat-feed` | [CelesTrak](https://celestrak.org) TLEs (`GROUP=visual` by default) | no | `TLE_UPDATE` (positioned) |
| **Vulnerabilities** | `intel/cve-feeder` | [NVD CVE 2.0 API](https://nvd.nist.gov/developers/vulnerabilities) | optional (`NVD_API_KEY` raises the rate limit) | `VULN_REPORT` |
| **Threat intel (IOCs)** | `intel/ioc-manager` | [abuse.ch Feodo Tracker](https://feodotracker.abuse.ch) botnet C2 IPs; [ThreatFox](https://threatfox.abuse.ch) with a free `THREATFOX_API_KEY` | no (Feodo) / free key (ThreatFox) | `IOC_REPORT` |
| **GNSS interference / RF** | `space-guard/rf-ingest` | RTL-SDR feed or recorded captures (GPSJam-style ADS-B) | no | `GNSS_INTERFERENCE`, `SATELLITE_PASS_RF` |

The heavy `space-guard/space-tracker` is the richer satellite path (live TLEs +
ML country attribution + the six-module war detector); `sat-feed` is the lean,
always-works alternative used in the `scenario` profile.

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
  `threatfox-api.abuse.ch`. A per-repo environment with these is the clean way;
  otherwise the connectors run on cached data.
- **API keys** (optional) go in the environment, never the repo: `NVD_API_KEY`,
  `THREATFOX_API_KEY`.

## Config

| Var | Default | Service |
|---|---|---|
| `CELESTRAK_GROUP` | `visual` | sat-feed — which satellite set to track |
| `MAX_SATS` | `120` | sat-feed — cap for a readable globe |
| `NVD_API_KEY` | _(unset)_ | cve-feeder — optional, higher NVD rate limit |
| `THREATFOX_API_KEY` | _(unset)_ | ioc-manager — use ThreatFox instead of Feodo |

## Legal / ToS

All sources are public OSINT used within their terms: CelesTrak and NVD are open
feeds; abuse.ch feeds are free for non-commercial research. The feeds are
**read-only** — nothing here contacts or probes the indicators it ingests.
