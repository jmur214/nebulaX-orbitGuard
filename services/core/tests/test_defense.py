"""Blue containment: /defense endpoints and the containment scoreboard."""
from datetime import datetime, timedelta, timezone

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import scoring  # noqa: E402

T0 = datetime(2026, 12, 3, 12, 0, 0, tzinfo=timezone.utc)


def ev(channel, event_type, origin="x", secs=0, ctx=None, payload=None):
    return {"timestamp": T0 + timedelta(seconds=secs), "origin_module": origin,
            "event_type": event_type, "severity": "INFO",
            "context": ctx or {}, "payload": payload or {}, "channel": channel}


# --- endpoints -----------------------------------------------------------

async def test_block_adds_to_blocklist_and_emits_event(client):
    r = await client.post("/defense/block", json={"ip": "172.18.0.9", "reason": "BF-001"})
    assert r.status_code == 200
    body = r.json()
    assert body["newly_blocked"] is True and "172.18.0.9" in (await client.get("/defense/blocklist")).json()["blocked"]
    # a RESPONSE_ACTION evidence event was recorded
    recent = (await client.get("/events/recent", params={"limit": 50})).json()
    assert any(e["event_type"] == "RESPONSE_ACTION" and e["context"]["related_ip"] == "172.18.0.9"
               for e in recent)


async def test_block_is_idempotent(client):
    await client.post("/defense/block", json={"ip": "10.0.0.5"})
    second = await client.post("/defense/block", json={"ip": "10.0.0.5"})
    assert second.json()["newly_blocked"] is False
    # only one RESPONSE_ACTION despite two block calls
    recent = (await client.get("/events/recent", params={"limit": 50})).json()
    assert sum(1 for e in recent if e["event_type"] == "RESPONSE_ACTION"
               and e["context"]["related_ip"] == "10.0.0.5") == 1


async def test_unblock_removes(client):
    await client.post("/defense/block", json={"ip": "10.0.0.6"})
    await client.post("/defense/unblock", json={"ip": "10.0.0.6"})
    assert "10.0.0.6" not in (await client.get("/defense/blocklist")).json()["blocked"]


# --- containment scoring -------------------------------------------------

def test_mttc_from_detection_to_block():
    evidence = [
        ev("evidence", "THREAT_DETECTED", origin="blue.sentinel", secs=0, ctx={"related_ip": "1.2.3.4"}),
        ev("evidence", "RESPONSE_ACTION", origin="blue.responder", secs=20, ctx={"related_ip": "1.2.3.4"}),
    ]
    b = scoring.blue_score([], evidence)
    assert b["ips_contained"] == 1
    assert b["mttc_seconds"] == 20.0


def test_no_containment_leaves_metrics_empty():
    b = scoring.blue_score([], [ev("evidence", "THREAT_DETECTED", ctx={"related_ip": "1.2.3.4"})])
    assert b["ips_contained"] == 0
    assert b["mttc_seconds"] is None


def test_director_reports_sources_contained():
    evidence = [
        ev("evidence", "THREAT_DETECTED", secs=0, ctx={"related_ip": "1.2.3.4"}),
        ev("evidence", "RESPONSE_ACTION", secs=5, ctx={"related_ip": "1.2.3.4"}),
    ]
    sb = scoring.scoreboards([], evidence)
    assert sb["director"]["mission_impact"]["sources_contained"] == 1
