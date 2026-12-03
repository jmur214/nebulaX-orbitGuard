"""OSINT situational-awareness report.

Turns the current intel (the same aggregation the /osint API serves) into a
single shareable report — Markdown for machines/notes, HTML for a clean browser
view. Pure functions over event dicts, so they unit-test without a DB. This is
what makes the OSINT surface a *tool*: you can export the current picture.
"""
from __future__ import annotations

import html
from datetime import datetime, timezone
from typing import List

import osint as osint_mod


def build(events: List[dict], generated_at: datetime | None = None) -> dict:
    """Assemble the report payload from current OSINT events."""
    ov = osint_mod.overview(events)
    rk = osint_mod.risk(events)
    space = osint_mod.space_sa(events)
    gen = generated_at or datetime.now(timezone.utc)
    return {
        "title": "OrbitGuard OSINT — Situational Awareness Report",
        "generated_at": gen.replace(microsecond=0).isoformat(),
        "summary": {
            "satellites_tracked": ov["satellites"]["tracked"],
            "cves": ov["cyber"]["cves"],
            "actively_exploited": ov["cyber"]["actively_exploited"],
            "indicators": ov["cyber"]["indicators"],
            "conjunction_warnings": ov["space_sa"]["conjunction_warnings"],
            "critical_conjunctions": ov["space_sa"]["critical_conjunctions"],
            "geomagnetic_storm": ov["space_sa"]["geomagnetic_storm"],
            "kp_index": ov["space_sa"]["kp_index"],
        },
        "environment": rk["environment"],
        "satellites_at_risk": rk["satellites_at_risk"][:10],
        "top_cves": ov["top_cves"],
        "top_indicators": ov["top_indicators"],
        "conjunctions": space["conjunctions"][:10],
        "launches": space["launches"][:10],
        "sources": ["CelesTrak", "NVD", "CISA KEV", "FIRST EPSS", "abuse.ch",
                    "Launch Library 2", "NOAA SWPC", "SOCRATES/CDM"],
    }


def _yn(v) -> str:
    return "YES" if v else "no"


def render_markdown(r: dict) -> str:
    s = r["summary"]
    env = r["environment"]
    out = [
        f"# {r['title']}",
        f"_Generated {r['generated_at']} · sources: {', '.join(r['sources'])} (live when reachable, cached otherwise)_",
        "",
        "## Headline",
        f"- Satellites tracked: **{s['satellites_tracked']}**",
        f"- CVEs in feed: **{s['cves']}** ({s['actively_exploited']} actively exploited / CISA KEV)",
        f"- Threat indicators: **{s['indicators']}**",
        f"- Conjunction warnings: **{s['conjunction_warnings']}** ({s['critical_conjunctions']} under 1 km)",
        f"- Geomagnetic storm: **{_yn(s['geomagnetic_storm'])}**"
        + (f" (Kp {s['kp_index']})" if s.get("kp_index") is not None else ""),
        "",
        "## Operating environment",
        f"- Geomagnetic storm: {_yn(env.get('geomagnetic_storm'))}",
        f"- GNSS interference: {_yn(env.get('gnss_interference'))}",
        f"- Active ground-segment KEV CVEs: {env.get('active_ground_segment_cves', 0)}",
        "",
        "## Satellites at risk",
    ]
    if r["satellites_at_risk"]:
        out.append("| Satellite | Op | Risk | Score | Closest approach |")
        out.append("|---|---|---|---|---|")
        for s2 in r["satellites_at_risk"]:
            out.append(f"| {s2['sat_name']} | {s2.get('country','UNK')} | {s2['risk_level']} | "
                       f"{s2['risk_score']} | {s2['closest_conjunction_km']} km "
                       f"({s2.get('conjunction_with','?')}) |")
    else:
        out.append("_No satellites at elevated risk._")

    out += ["", "## Priority vulnerabilities"]
    if r["top_cves"]:
        for c in r["top_cves"]:
            flags = []
            if c.get("kev"):
                flags.append("KEV")
            if c.get("epss") is not None:
                flags.append(f"EPSS {c['epss'] * 100:.0f}%")
            tag = f" ({', '.join(flags)})" if flags else ""
            out.append(f"- **{c['cve_id']}** CVSS {c.get('cvss','?')}{tag}")
    else:
        out.append("_None._")

    out += ["", "## Threat indicators"]
    if r["top_indicators"]:
        for i in r["top_indicators"]:
            out.append(f"- `{i['ioc']}` — {i.get('malware') or i.get('ioc_type') or 'indicator'}")
    else:
        out.append("_None._")

    out += ["", "## Space situational awareness"]
    out.append("**Conjunctions (closest first):**")
    if r["conjunctions"]:
        for c in r["conjunctions"]:
            out.append(f"- {c.get('primary')} / {c.get('secondary')} — {c.get('miss_distance_km')} km")
    else:
        out.append("_None._")
    out.append("")
    out.append("**Upcoming launches:**")
    if r["launches"]:
        for l in r["launches"]:
            out.append(f"- {l.get('name')} — {l.get('net','TBD')}")
    else:
        out.append("_None._")
    out.append("")
    return "\n".join(out)


def render_html(r: dict) -> str:
    """Self-contained, dark, print-friendly HTML view of the report."""
    e = html.escape
    s = r["summary"]
    env = r["environment"]

    def rows(items, cols):
        return "".join("<tr>" + "".join(f"<td>{e(str(c))}</td>" for c in row) + "</tr>" for row in items) \
            or f'<tr><td colspan="{cols}" class="muted">None</td></tr>'

    risk_rows = [[x["sat_name"], x.get("country", "UNK"), x["risk_level"], x["risk_score"],
                  f"{x['closest_conjunction_km']} km ({x.get('conjunction_with','?')})"]
                 for x in r["satellites_at_risk"]]
    cve_rows = [[c["cve_id"], c.get("cvss", "?"), "KEV" if c.get("kev") else "",
                 (f"{c['epss']*100:.0f}%" if c.get("epss") is not None else "")]
                for c in r["top_cves"]]
    ioc_rows = [[i["ioc"], i.get("malware") or i.get("ioc_type") or "indicator"] for i in r["top_indicators"]]
    conj_rows = [[c.get("primary"), c.get("secondary"), f"{c.get('miss_distance_km')} km"] for c in r["conjunctions"]]
    launch_rows = [[l.get("name"), l.get("net", "TBD")] for l in r["launches"]]

    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(r['title'])}</title>
<style>
  :root {{ color-scheme: dark; }}
  body {{ background:#0a0f1e; color:#e2e8f0; font-family: ui-monospace, 'SF Mono', Menlo, monospace;
         max-width: 920px; margin: 0 auto; padding: 32px 20px; line-height: 1.5; }}
  h1 {{ color:#fbbf24; font-size: 1.5rem; margin-bottom: 4px; }}
  h2 {{ color:#f59e0b; font-size: 1rem; border-bottom:1px solid #78350f55; padding-bottom:6px; margin-top:28px; text-transform:uppercase; letter-spacing:.12em; }}
  .meta {{ color:#64748b; font-size:.8rem; margin-bottom: 20px; }}
  .tiles {{ display:grid; grid-template-columns: repeat(auto-fit,minmax(150px,1fr)); gap:10px; margin:16px 0; }}
  .tile {{ background:#0f172a; border:1px solid #1e293b; padding:12px; }}
  .tile .k {{ color:#64748b; font-size:.65rem; text-transform:uppercase; letter-spacing:.1em; }}
  .tile .v {{ font-size:1.6rem; font-weight:800; }}
  table {{ width:100%; border-collapse:collapse; font-size:.85rem; margin-top:8px; }}
  th,td {{ text-align:left; padding:6px 10px; border-bottom:1px solid #1e293b; }}
  th {{ color:#64748b; font-weight:600; text-transform:uppercase; font-size:.7rem; }}
  .muted {{ color:#475569; }}
  .crit {{ color:#f87171; font-weight:700; }}
  @media print {{ body {{ background:#fff; color:#000; }} }}
</style></head><body>
<h1>{e(r['title'])}</h1>
<div class="meta">Generated {e(r['generated_at'])} · sources: {e(', '.join(r['sources']))} — live when reachable, cached otherwise</div>

<div class="tiles">
  <div class="tile"><div class="k">Satellites</div><div class="v">{s['satellites_tracked']}</div></div>
  <div class="tile"><div class="k">CVEs</div><div class="v">{s['cves']}</div></div>
  <div class="tile"><div class="k">Actively exploited</div><div class="v {'crit' if s['actively_exploited'] else ''}">{s['actively_exploited']}</div></div>
  <div class="tile"><div class="k">Indicators</div><div class="v">{s['indicators']}</div></div>
  <div class="tile"><div class="k">Conjunction warns</div><div class="v {'crit' if s['critical_conjunctions'] else ''}">{s['conjunction_warnings']}</div></div>
  <div class="tile"><div class="k">Geomag storm</div><div class="v {'crit' if s['geomagnetic_storm'] else ''}">{_yn(s['geomagnetic_storm'])}</div></div>
</div>

<h2>Operating environment</h2>
<p>Geomagnetic storm: <b>{_yn(env.get('geomagnetic_storm'))}</b> · GNSS interference: <b>{_yn(env.get('gnss_interference'))}</b> · Active ground-segment KEV CVEs: <b>{env.get('active_ground_segment_cves',0)}</b></p>

<h2>Satellites at risk</h2>
<table><tr><th>Satellite</th><th>Op</th><th>Level</th><th>Score</th><th>Closest approach</th></tr>{rows(risk_rows,5)}</table>

<h2>Priority vulnerabilities</h2>
<table><tr><th>CVE</th><th>CVSS</th><th>KEV</th><th>EPSS</th></tr>{rows(cve_rows,4)}</table>

<h2>Threat indicators</h2>
<table><tr><th>Indicator</th><th>Context</th></tr>{rows(ioc_rows,2)}</table>

<h2>Space situational awareness</h2>
<table><tr><th>Primary</th><th>Secondary</th><th>Miss distance</th></tr>{rows(conj_rows,3)}</table>
<table style="margin-top:14px"><tr><th>Upcoming launch</th><th>NET</th></tr>{rows(launch_rows,2)}</table>

</body></html>"""
