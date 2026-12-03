"""Director timeline + after-action report."""
from datetime import datetime, timedelta, timezone

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import director  # noqa: E402
import scoring  # noqa: E402
from conftest import make_event, TRUTH_HEADERS  # noqa: E402

T0 = datetime(2026, 12, 3, 12, 0, 0, tzinfo=timezone.utc)


def ev(channel, event_type, origin="x", secs=0, ctx=None, payload=None):
    return {"timestamp": T0 + timedelta(seconds=secs), "origin_module": origin,
            "event_type": event_type, "severity": "INFO",
            "context": ctx or {}, "payload": payload or {}, "channel": channel}


# --- timeline ------------------------------------------------------------

def test_timeline_interleaves_and_sorts_newest_first():
    truth = [ev("ground_truth", "EXPLOIT_SUCCESS", origin="red.x", secs=10,
                ctx={"mitre_attack_id": "T1190"})]
    evidence = [ev("evidence", "THREAT_DETECTED", origin="blue.sentinel", secs=20),
                ev("evidence", "RESPONSE_ACTION", origin="blue.responder", secs=30)]
    tl = director.timeline(truth, evidence)
    assert [e["event_type"] for e in tl] == ["RESPONSE_ACTION", "THREAT_DETECTED", "EXPLOIT_SUCCESS"]
    assert tl[-1]["actor"] == "red" and tl[-1]["ground_truth"] is True
    assert tl[-1]["technique"] == "T1190"


def test_timeline_marks_space_domain_for_unauthorized_command():
    evidence = [ev("evidence", "THREAT_DETECTED", origin="space.mission-control",
                   payload={"alert_title": "Unauthorized spacecraft command"})]
    entry = director.timeline([], evidence)[0]
    assert entry["domain"] == "space"
    assert entry["actor"] == "space"


def test_timeline_respects_limit():
    evidence = [ev("evidence", "WEB_TRAFFIC", secs=i) for i in range(100)]
    assert len(director.timeline([], evidence, limit=10)) == 10


# --- after-action --------------------------------------------------------

def test_after_action_defenders_held():
    aa = director.after_action(scoring.scoreboards([], []))
    assert "held" in aa["verdict"].lower()
    assert aa["defcon"] == 5


def test_after_action_critical_on_unauthorized_command():
    evidence = [ev("evidence", "THREAT_DETECTED", origin="space.mission-control",
                   payload={"unexplained_commands": 1})]
    aa = director.after_action(scoring.scoreboards([], evidence))
    assert aa["verdict"].startswith("CRITICAL")
    assert any("command link" in r for r in aa["recommendations"])


def test_after_action_recommends_coverage_when_low():
    truth = [ev("ground_truth", "EXPLOIT_SUCCESS", secs=i) for i in range(5)]
    aa = director.after_action(scoring.scoreboards(truth, []))
    assert any("coverage" in r.lower() for r in aa["recommendations"])


# --- endpoints -----------------------------------------------------------

async def test_timeline_endpoint(client):
    await client.post("/truth/ingest", headers=TRUTH_HEADERS,
                      json=make_event(origin_module="red.attack.engine",
                                      event_type="EXPLOIT_SUCCESS"))
    await client.post("/events/ingest",
                      json=make_event(origin_module="blue.sentinel",
                                      event_type="THREAT_DETECTED"))
    body = (await client.get("/director/timeline")).json()
    assert len(body["timeline"]) == 2
    assert {"red", "blue"} <= {e["actor"] for e in body["timeline"]}


async def test_afteraction_endpoint(client):
    body = (await client.get("/director/afteraction")).json()
    assert "verdict" in body and "recommendations" in body and "highlights" in body
