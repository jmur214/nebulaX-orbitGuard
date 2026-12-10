"""abuse.ch IOC parser tests (Feodo + ThreatFox), incl. the cached sample."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import feed  # noqa: E402

CACHED = Path(__file__).resolve().parents[1] / "cached" / "feodo_sample.json"


def test_parses_cached_feodo():
    records = json.loads(CACHED.read_text())
    events = feed.parse_feodo(records)
    assert len(events) == 5          # real Feodo blocklist snapshot
    first = events[0]
    assert first["event_meta"]["event_type"] == "IOC_REPORT"
    assert first["payload"]["ioc"] == "162.243.103.246"
    assert first["payload"]["ioc_type"] == "ip"
    assert first["payload"]["malware"] == "Emotet"
    assert first["context"]["related_ip"] == "162.243.103.246"   # IP IOCs carry related_ip
    assert first["payload"]["source"] == "abuse.ch Feodo Tracker"
    assert first["payload"]["as_name"] == "DIGITALOCEAN-ASN"
    assert first["payload"]["last_online"] == "2026-03-07"


def test_feodo_skips_records_without_ip():
    assert feed.parse_feodo([{"port": 443}]) == []


def test_parses_threatfox():
    body = {"query_status": "ok", "data": [
        {"ioc": "evil.example.com", "ioc_type": "domain", "malware_printable": "Cobalt Strike",
         "threat_type": "botnet_cc", "confidence_level": 90, "first_seen": "2024-05-20"},
        {"ioc": "9.9.9.9", "ioc_type": "ip:port", "malware_printable": "AgentTesla",
         "threat_type": "payload_delivery", "confidence_level": 75},
    ]}
    events = feed.parse_threatfox(body)
    assert len(events) == 2
    assert events[0]["payload"]["ioc_type"] == "domain"
    assert events[1]["payload"]["ioc_type"] == "ip"          # ip:port -> ip
    assert events[1]["context"]["related_ip"] == "9.9.9.9"
    assert events[0]["payload"]["malware"] == "Cobalt Strike"


def test_threatfox_error_status():
    assert feed.parse_threatfox({"query_status": "no_result", "data": []}) == []
