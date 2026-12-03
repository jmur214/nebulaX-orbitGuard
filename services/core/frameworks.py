"""Framework mapping — SPARTA (space) + MITRE ATT&CK (enterprise/ICS).

Maps the techniques observed in the range (and real-world OSINT tagged with an
ATT&CK id) onto SPARTA, The Aerospace Corporation's space-system attack
framework, so coverage can be read in space-domain terms. The SPARTA content
here is a curated subset of the public framework (sparta.aerospace.org); the
crosswalk is this project's mapping, not an official one.
"""
from __future__ import annotations

from typing import Dict, List

# SPARTA tactics (space-system kill chain).
SPARTA_TACTICS = [
    ("ST0001", "Reconnaissance"),
    ("ST0002", "Resource Development"),
    ("ST0003", "Initial Access"),
    ("ST0004", "Execution"),
    ("ST0005", "Persistence"),
    ("ST0006", "Defense Evasion"),
    ("ST0007", "Lateral Movement"),
    ("ST0008", "Exfiltration"),
    ("ST0009", "Impact"),
]
TACTIC_NAME = dict(SPARTA_TACTICS)

# Curated SPARTA techniques used by this project's scenarios.
SPARTA_TECHNIQUES = {
    "REC-0005": {"name": "Eavesdrop / gather system information", "tactic": "ST0001"},
    "IA-0007":  {"name": "Compromise ground system", "tactic": "ST0003"},
    "IA-0004":  {"name": "Secondary/backup communication channel", "tactic": "ST0003"},
    "EX-0012":  {"name": "Modify on-board values / commanding", "tactic": "ST0004"},
    "EX-0001":  {"name": "Replay valid commands", "tactic": "ST0004"},
    "EXF-0003": {"name": "Eavesdropping / exfiltrate via ground", "tactic": "ST0008"},
    "IMP-0002": {"name": "Disruption of service", "tactic": "ST0009"},
    "IMP-0004": {"name": "Denial (GNSS/RF interference)", "tactic": "ST0009"},
}

# ATT&CK technique id -> SPARTA technique id (this project's crosswalk).
ATTACK_TO_SPARTA = {
    "T1046": "REC-0005",   # network service discovery -> recon
    "T1110": "IA-0007",    # brute force -> compromise ground system
    "T1190": "IA-0007",    # exploit public-facing app -> compromise ground system
    "T1041": "EXF-0003",   # exfiltration over C2 -> exfiltration via ground
    "T0855": "EX-0012",    # unauthorized command (ICS) -> modify on-board values
    "T0855.000": "EX-0012",
}

# ATT&CK technique id -> human label (for the ATT&CK side of the view).
ATTACK_LABEL = {
    "T1046": "Network Service Discovery",
    "T1110": "Brute Force",
    "T1190": "Exploit Public-Facing Application",
    "T1041": "Exfiltration Over C2 Channel",
    "T0855": "Unauthorized Command Message",
    "T1078": "Valid Accounts",
    "T1059": "Command and Scripting Interpreter",
    "T1189": "Drive-by Compromise",
}


def _observed_attack_ids(events: List[dict]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for e in events:
        tid = (e.get("context") or {}).get("mitre_attack_id")
        if not tid:
            continue
        tid = tid.split(" ")[0].split("(")[0].strip()
        counts[tid] = counts.get(tid, 0) + 1
    return counts


def coverage(events: List[dict]) -> dict:
    """SPARTA + ATT&CK coverage from observed techniques."""
    attack_counts = _observed_attack_ids(events)

    # ATT&CK side
    attack = [
        {"technique_id": tid, "name": ATTACK_LABEL.get(tid, tid), "count": n,
         "sparta": ATTACK_TO_SPARTA.get(tid)}
        for tid, n in sorted(attack_counts.items(), key=lambda kv: -kv[1])
    ]

    # SPARTA side, grouped by tactic
    sparta_counts: Dict[str, int] = {}
    for tid, n in attack_counts.items():
        stech = ATTACK_TO_SPARTA.get(tid)
        if stech:
            sparta_counts[stech] = sparta_counts.get(stech, 0) + n

    tactics = []
    for tac_id, tac_name in SPARTA_TACTICS:
        techs = [
            {"technique_id": st, "name": SPARTA_TECHNIQUES[st]["name"],
             "count": sparta_counts.get(st, 0),
             "observed": sparta_counts.get(st, 0) > 0}
            for st, meta in SPARTA_TECHNIQUES.items() if meta["tactic"] == tac_id
        ]
        tactics.append({
            "tactic_id": tac_id, "tactic": tac_name,
            "observed": any(t["observed"] for t in techs),
            "techniques": techs,
        })

    observed_tactics = sum(1 for t in tactics if t["observed"])
    return {
        "framework": "SPARTA (space) × MITRE ATT&CK",
        "note": "Curated SPARTA subset; crosswalk is this project's mapping.",
        "sparta_tactics_observed": observed_tactics,
        "sparta_tactics_total": len(SPARTA_TACTICS),
        "attack_techniques": attack,
        "sparta": tactics,
    }
