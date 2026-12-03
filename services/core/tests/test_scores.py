"""Four-role scoreboards — pure scoring logic and the /scores endpoint."""
from datetime import datetime, timedelta, timezone

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import scoring  # noqa: E402
from conftest import make_event, TRUTH_HEADERS  # noqa: E402

T0 = datetime(2026, 12, 3, 12, 0, 0, tzinfo=timezone.utc)


def ev(channel, event_type, origin="x", secs=0, ctx=None, payload=None):
    return {
        "timestamp": T0 + timedelta(seconds=secs),
        "origin_module": origin,
        "event_type": event_type,
        "severity": "INFO",
        "context": ctx or {},
        "payload": payload or {},
        "channel": channel,
    }


# --- pure scoring --------------------------------------------------------

def test_red_counts_actions_objectives_techniques():
    truth = [
        ev("ground_truth", "ATTACK_ACTION", ctx={"mitre_attack_id": "T1110", "related_asset_id": "HONEYPOT-01"}),
        ev("ground_truth", "EXPLOIT_SUCCESS", ctx={"mitre_attack_id": "T1190", "related_asset_id": "WEB-PORTAL-01"}),
        ev("ground_truth", "EXPLOIT_SUCCESS", ctx={"mitre_attack_id": "T0855", "related_asset_id": "ASTRA-1"}),
    ]
    r = scoring.red_score(truth)
    assert r["actions"] == 3
    assert r["objectives_completed"] == 2
    assert r["techniques_used"] == ["T0855", "T1110", "T1190"]
    assert "ASTRA-1" in r["assets_targeted"]


def test_blue_coverage_and_mttd():
    truth = [
        ev("ground_truth", "EXPLOIT_SUCCESS", secs=0),
        ev("ground_truth", "ATTACK_ACTION", secs=100),
    ]
    evidence = [
        ev("evidence", "THREAT_DETECTED", origin="blue.sentinel", secs=30),   # catches action @0
        ev("evidence", "THREAT_DETECTED", origin="blue.ids.suricata", secs=160),  # catches action @100
    ]
    b = scoring.blue_score(truth, evidence)
    assert b["red_actions"] == 2
    assert b["actions_detected"] == 2
    assert b["coverage_pct"] == 100.0
    assert b["mttd_seconds"] == 45.0          # median of 30 and 60
    assert b["false_positives"] == 0


def test_blue_partial_coverage_and_false_positive():
    truth = [ev("ground_truth", "EXPLOIT_SUCCESS", secs=0),
             ev("ground_truth", "ATTACK_ACTION", secs=50)]
    evidence = [ev("evidence", "THREAT_DETECTED", secs=10)]   # catches 1 of 2
    b = scoring.blue_score(truth, evidence)
    assert b["actions_detected"] == 1
    assert b["coverage_pct"] == 50.0
    # a detection well before any action (beyond the match tolerance) is a false positive
    evidence2 = [ev("evidence", "THREAT_DETECTED", secs=-60)]
    b2 = scoring.blue_score(truth, evidence2)
    assert b2["actions_detected"] == 0
    assert b2["false_positives"] == 1


def test_space_authenticity_and_unauthorized():
    evidence = [
        ev("evidence", "SPACECRAFT_TELEMETRY", origin="space.mission-control",
           payload={"link": "UP", "orbit": {"in_contact": False}}),
        ev("evidence", "COMMAND_SENT", origin="space.mission-control"),
        ev("evidence", "THREAT_DETECTED", origin="space.mission-control",
           payload={"unexplained_commands": 2}),
    ]
    s = scoring.space_score(evidence)
    assert s["link"] == "UP"
    assert s["authorized_commands"] == 1
    assert s["unauthorized_commands"] == 1     # one unauthorized-command alert
    assert s["command_authenticity_pct"] == 50.0     # 1 authorized of 2
    assert s["orbit"] == {"in_contact": False}


def test_director_defcon_escalates_with_impact():
    calm = scoring.scoreboards([], [])
    assert calm["director"]["defcon"] == 5
    assert calm["director"]["status"] == "NOMINAL"

    # an unauthorized spacecraft command is severe on its own
    truth = [ev("ground_truth", "EXPLOIT_SUCCESS") for _ in range(3)]
    evidence = [ev("evidence", "THREAT_DETECTED", origin="space.mission-control",
                   payload={"unexplained_commands": 1})]
    sb = scoring.scoreboards(truth, evidence)
    assert sb["director"]["defcon"] <= 2
    assert sb["director"]["status"] == "CRITICAL"
    assert sb["director"]["mission_impact"]["unauthorized_spacecraft_commands"] == 1
    assert sb["director"]["mission_impact"]["successful_intrusions"] == 3


# --- endpoint ------------------------------------------------------------

async def test_scores_endpoint_empty(client):
    r = await client.get("/scores")
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"red", "blue", "space", "director"}
    assert body["director"]["defcon"] == 5


async def test_scores_endpoint_reflects_both_channels(client):
    # red action -> ground truth; blue detection + space alert -> evidence
    await client.post("/truth/ingest", headers=TRUTH_HEADERS,
                      json=make_event(origin_module="red.attack.engine",
                                      event_type="EXPLOIT_SUCCESS",
                                      context={"mitre_attack_id": "T1190"}))
    await client.post("/events/ingest",
                      json=make_event(origin_module="blue.sentinel",
                                      event_type="THREAT_DETECTED"))
    await client.post("/events/ingest",
                      json=make_event(origin_module="space.mission-control",
                                      event_type="THREAT_DETECTED",
                                      payload={"unexplained_commands": 1}))
    body = (await client.get("/scores")).json()
    assert body["red"]["objectives_completed"] == 1
    assert body["red"]["technique_count"] == 1
    assert body["blue"]["detections"] == 2
    assert body["space"]["unauthorized_commands"] == 1
    assert body["director"]["defcon"] <= 2
