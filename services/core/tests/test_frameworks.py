"""SPARTA x ATT&CK framework mapping."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import frameworks  # noqa: E402
from conftest import make_event, TRUTH_HEADERS  # noqa: E402


def ev(attack_id):
    return {"event_type": "ATTACK_ACTION", "context": {"mitre_attack_id": attack_id},
            "payload": {}, "channel": "ground_truth"}


def test_maps_attack_to_sparta_tactics():
    cov = frameworks.coverage([ev("T1046"), ev("T1190"), ev("T0855")])
    observed = {t["tactic"] for t in cov["sparta"] if t["observed"]}
    assert "Reconnaissance" in observed        # T1046
    assert "Initial Access" in observed        # T1190
    assert "Execution" in observed             # T0855 -> modify on-board values
    assert cov["sparta_tactics_observed"] == 3


def test_attack_side_lists_techniques_with_counts():
    cov = frameworks.coverage([ev("T1110"), ev("T1110"), ev("T1041")])
    bf = next(a for a in cov["attack_techniques"] if a["technique_id"] == "T1110")
    assert bf["count"] == 2
    assert bf["name"] == "Brute Force"
    assert bf["sparta"] == "IA-0007"


def test_handles_dirty_attack_ids():
    cov = frameworks.coverage([{"context": {"mitre_attack_id": "T1110 (Brute Force)"},
                                "payload": {}}])
    assert any(a["technique_id"] == "T1110" for a in cov["attack_techniques"])


def test_empty_is_zero_coverage():
    cov = frameworks.coverage([])
    assert cov["sparta_tactics_observed"] == 0
    assert cov["sparta_tactics_total"] == 9


async def test_frameworks_endpoint(client):
    await client.post("/truth/ingest", headers=TRUTH_HEADERS,
                      json=make_event(origin_module="red.attack.engine",
                                      event_type="EXPLOIT_SUCCESS",
                                      context={"mitre_attack_id": "T0855"}))
    cov = (await client.get("/osint/frameworks")).json()
    assert cov["sparta_tactics_observed"] >= 1
    assert any(a["technique_id"] == "T0855" for a in cov["attack_techniques"])
