"""Director view — the cross-domain timeline and the after-action report.

The director (white cell) sees both streams. The timeline interleaves what the
adversary actually did (ground truth) with what the defenders observed and did
(evidence) into one chronological narrative. The after-action report turns the
scoreboards into a verdict and concrete recommendations.

Pure functions over plain event dicts, unit-tested.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional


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


# event_type -> (actor, domain, short label)
_LABELS = {
    "ATTACK_ACTION": ("red", "cyber", "Adversary action"),
    "EXPLOIT_SUCCESS": ("red", "cyber", "Adversary objective reached"),
    "CREDENTIAL_CRACKED": ("red", "cyber", "Credentials cracked"),
    "THREAT_DETECTED": ("blue", "cyber", "Detection"),
    "RESPONSE_ACTION": ("blue", "cyber", "Containment"),
    "ACCESS_BLOCKED": ("blue", "cyber", "Blocked source refused"),
    "SPACECRAFT_TELEMETRY": ("space", "space", "Spacecraft telemetry"),
    "COMMAND_SENT": ("space", "space", "Authorized command"),
    "AUTH_FAILURE": ("target", "cyber", "Failed login"),
    "AUTH_SUCCESS": ("target", "cyber", "Login accepted"),
    "WEB_TRAFFIC": ("target", "cyber", "Web request"),
}


def _classify(e: dict):
    et = e.get("event_type", "")
    actor, domain, label = _LABELS.get(et, ("system", "cyber", et.replace("_", " ").title()))
    # A space-origin threat detection is a space-domain event (unauthorized cmd).
    if et == "THREAT_DETECTED" and str(e.get("origin_module", "")).startswith("space."):
        return "space", "space", "Unauthorized command detected"
    return actor, domain, label


def timeline(truth: List[dict], evidence: List[dict], limit: int = 60) -> List[dict]:
    """Interleaved newest-first cross-domain narrative."""
    entries = []
    for e in list(truth) + list(evidence):
        ts = _ts(e)
        if ts is None:
            continue
        actor, domain, label = _classify(e)
        ctx = e.get("context") or {}
        pay = e.get("payload") or {}
        entries.append({
            "ts": ts.isoformat(),
            "actor": actor,
            "domain": domain,
            "label": label,
            "event_type": e.get("event_type"),
            "technique": ctx.get("mitre_attack_id"),
            "asset": ctx.get("related_asset_id"),
            "ip": ctx.get("related_ip"),
            "detail": pay.get("alert_title") or pay.get("details") or pay.get("reason"),
            "ground_truth": e.get("channel") == "ground_truth",
        })
    entries.sort(key=lambda x: x["ts"], reverse=True)
    return entries[:limit]


def after_action(scores: dict) -> dict:
    """Verdict + recommendations from the scoreboards."""
    red, blue, space, director = scores["red"], scores["blue"], scores["space"], scores["director"]

    unauth = space["unauthorized_commands"]
    objectives = red["objectives_completed"]
    coverage = blue["coverage_pct"]
    contained = blue["ips_contained"]

    if unauth > 0:
        verdict = "CRITICAL — the spacecraft was commanded without authorization."
    elif objectives == 0:
        verdict = "Defenders held — the adversary completed no objectives."
    elif contained > 0 and coverage >= 60:
        verdict = "Defenders contained the adversary after some success."
    elif coverage < 40:
        verdict = "Adversary largely operated undetected."
    else:
        verdict = "Mixed outcome — both sides scored."

    recs: List[str] = []
    if unauth > 0:
        recs.append("Add authentication to the spacecraft command link (mitigates ATT&CK ICS T0855).")
    if coverage < 70:
        recs.append(f"Improve detection coverage — only {coverage}% of adversary actions were detected.")
    if blue["detections"] > 0 and blue["mttc_seconds"] is None:
        recs.append("Detections were not contained — enable response actions (AUTO_CONTAIN).")
    if blue["false_positives"] > blue["actions_detected"]:
        recs.append("High false-positive rate — tune detection rules.")
    if red["technique_count"] >= 3 and coverage >= 70:
        recs.append("Good breadth of coverage across techniques; consider reducing time-to-contain.")
    if not recs:
        recs.append("No major gaps in this window.")

    return {
        "verdict": verdict,
        "defcon": director["defcon"],
        "status": director["status"],
        "highlights": {
            "adversary_objectives": objectives,
            "techniques_used": red["technique_count"],
            "detection_coverage_pct": coverage,
            "sources_contained": contained,
            "unauthorized_spacecraft_commands": unauth,
            "mean_time_to_detect_s": blue["mttd_seconds"],
            "mean_time_to_contain_s": blue["mttc_seconds"],
        },
        "recommendations": recs,
    }
