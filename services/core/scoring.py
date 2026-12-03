"""Four-role scoreboards for the exercise (docs/VISION.md).

Each role is scored on its own terms, from the two event streams:
  - red actions come from GROUND TRUTH (what the adversary actually did),
  - defender signals come from EVIDENCE (what was observed).

Core computes this because it is the one component that sees both streams; the
numbers are the "white cell" view a director would grade from. This replaces
the old single red-vs-blue DEFCON — the one fused threat level now lives only
in the director scoreboard.

Pure functions over plain event dicts so they are unit-testable without a DB.
Each event is expected to look like an EventModel row:
  {timestamp, origin_module, event_type, severity, context{}, payload{}, channel}
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Iterable, List, Optional

# Red actions that count as "an action taken" (ground truth).
RED_ACTION_TYPES = {"ATTACK_ACTION", "EXPLOIT_SUCCESS", "CREDENTIAL_CRACKED"}
# A red action that achieved its objective.
RED_SUCCESS_TYPES = {"EXPLOIT_SUCCESS"}
# Evidence events that represent a blue detection.
DETECTION_TYPES = {"THREAT_DETECTED"}


def _ts(e) -> Optional[datetime]:
    v = e.get("timestamp")
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    if isinstance(v, str):
        try:
            d = datetime.fromisoformat(v.replace("Z", "+00:00"))
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _pct(numerator: float, denominator: float) -> float:
    if denominator <= 0:
        return 0.0
    return round(100.0 * numerator / denominator, 1)


def red_score(truth: List[dict]) -> dict:
    actions = [e for e in truth if e.get("event_type") in RED_ACTION_TYPES]
    successes = [e for e in actions if e.get("event_type") in RED_SUCCESS_TYPES]
    techniques = sorted({
        (e.get("context") or {}).get("mitre_attack_id")
        for e in actions
        if (e.get("context") or {}).get("mitre_attack_id")
    })
    return {
        "actions": len(actions),
        "objectives_completed": len(successes),
        "techniques_used": techniques,
        "technique_count": len(techniques),
        # Domains reached, for the kill-chain breadth.
        "assets_targeted": sorted({
            (e.get("context") or {}).get("related_asset_id")
            for e in actions if (e.get("context") or {}).get("related_asset_id")
        }),
    }


def blue_score(truth: List[dict], evidence: List[dict]) -> dict:
    """Detection coverage and mean-time-to-detect, truth vs. evidence.

    Coverage and MTTD are correlated heuristically by time: each red action is
    matched to the first detection that follows it. Good enough for an exercise
    scoreboard; it is not a forensic linkage.
    """
    actions = sorted((e for e in truth if e.get("event_type") in RED_ACTION_TYPES),
                     key=lambda e: _ts(e) or datetime.min.replace(tzinfo=timezone.utc))
    # Collapse repeated alerts for the same ongoing condition into one incident
    # (keyed by rule + source IP, earliest time), so a continuing attack does not
    # inflate the counts.
    all_detections = [e for e in evidence if e.get("event_type") in DETECTION_TYPES]
    incidents: dict = {}
    for d in all_detections:
        pay = d.get("payload") or {}
        ip = (d.get("context") or {}).get("related_ip")
        key = (pay.get("rule_id") or d.get("origin_module"), ip)
        dt = _ts(d)
        if dt is None:
            continue
        if key not in incidents or dt < incidents[key]["ts"]:
            incidents[key] = {"ts": dt, "ip": ip}
    detections = sorted(incidents.values(), key=lambda x: x["ts"])

    # A detection and the red action it catches are near-simultaneous — red
    # records ground truth as it acts, blue detects from the victim evidence at
    # the same moment — so match within a tolerance rather than strictly after.
    MATCH_TOLERANCE_S = 15.0
    detect_times = [d["ts"] for d in detections]
    matched = 0
    latencies: List[float] = []
    used = [False] * len(detect_times)
    for a in actions:
        at = _ts(a)
        if at is None:
            continue
        for i, dt in enumerate(detect_times):
            if not used[i] and dt >= at - timedelta(seconds=MATCH_TOLERANCE_S):
                used[i] = True
                matched += 1
                latencies.append(max(0.0, (dt - at).total_seconds()))
                break

    # Detections that matched no prior action look like false positives.
    false_positives = max(0, len(detections) - matched)

    # Containment: time from first detection of an IP to blocking it.
    first_detect: dict = {}
    for d in detections:
        ip = d["ip"]
        if ip and ip not in first_detect:
            first_detect[ip] = d["ts"]
    blocks = [e for e in evidence if e.get("event_type") == "RESPONSE_ACTION"]
    contained_ips = set()
    contain_latencies: List[float] = []
    for b in blocks:
        ip = (b.get("context") or {}).get("related_ip")
        bt = _ts(b)
        if not ip:
            continue
        contained_ips.add(ip)
        if ip in first_detect and bt and bt >= first_detect[ip]:
            contain_latencies.append((bt - first_detect[ip]).total_seconds())

    return {
        "detections": len(detections),
        "red_actions": len(actions),
        "actions_detected": matched,
        "coverage_pct": _pct(matched, len(actions)),
        "false_positives": false_positives,
        "mttd_seconds": round(median(latencies), 1) if latencies else None,
        "ips_contained": len(contained_ips),
        "mttc_seconds": round(median(contain_latencies), 1) if contain_latencies else None,
    }


def space_score(evidence: List[dict]) -> dict:
    tlm = [e for e in evidence if e.get("event_type") == "SPACECRAFT_TELEMETRY"]
    authorized = [e for e in evidence if e.get("event_type") == "COMMAND_SENT"]
    space_threats = [
        e for e in evidence
        if e.get("event_type") == "THREAT_DETECTED"
        and str(e.get("origin_module", "")).startswith("space.")
    ]
    # Count unauthorized-command detections (alerts), not a sum of per-cycle
    # deltas — a continuing attack would otherwise inflate without bound.
    unauthorized = len(space_threats)
    latest = tlm[0] if tlm else None   # callers pass newest-first
    link = "UNKNOWN"
    orbit = None
    if latest:
        p = latest.get("payload") or {}
        link = p.get("link", "UNKNOWN")
        orbit = p.get("orbit")
    total_cmds = len(authorized) + unauthorized
    return {
        "link": link,
        "telemetry_packets": len(tlm),
        "authorized_commands": len(authorized),
        "unauthorized_commands": unauthorized,
        "command_authenticity_pct": _pct(len(authorized), total_cmds) if total_cmds else 100.0,
        "orbit": orbit,
    }


def _defcon(red: dict, blue: dict, space: dict) -> int:
    """Single fused threat condition, 5 (calm) -> 1 (severe).

    Driven by real mission impact: successful intrusions, undetected activity,
    and unauthorized spacecraft commands. This is the only DEFCON in the system.
    """
    level = 5
    objectives = red["objectives_completed"]
    undetected = max(0, blue["red_actions"] - blue["actions_detected"])
    unauth_cmd = space["unauthorized_commands"]

    if objectives >= 1 or undetected >= 3:
        level = 4
    if objectives >= 3 or undetected >= 6:
        level = 3
    if objectives >= 5 or unauth_cmd >= 1:
        level = 2
    if unauth_cmd >= 1 and objectives >= 3:
        level = 1
    return level


def director_score(red: dict, blue: dict, space: dict) -> dict:
    defcon = _defcon(red, blue, space)
    # Mission impact in concrete terms.
    impact = {
        "unauthorized_spacecraft_commands": space["unauthorized_commands"],
        "successful_intrusions": red["objectives_completed"],
        "undetected_actions": max(0, blue["red_actions"] - blue["actions_detected"]),
        "sources_contained": blue.get("ips_contained", 0),
    }
    status = "NOMINAL"
    if defcon <= 2:
        status = "CRITICAL"
    elif defcon <= 4:
        status = "ELEVATED"
    return {
        "defcon": defcon,
        "status": status,
        "mission_impact": impact,
        "detection_coverage_pct": blue["coverage_pct"],
    }


def scoreboards(truth: Iterable[dict], evidence: Iterable[dict]) -> dict:
    truth = list(truth)
    evidence = list(evidence)
    red = red_score(truth)
    blue = blue_score(truth, evidence)
    space = space_score(evidence)
    director = director_score(red, blue, space)
    return {"red": red, "blue": blue, "space": space, "director": director}
