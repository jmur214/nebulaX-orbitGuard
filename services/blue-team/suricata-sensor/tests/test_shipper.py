"""Shipper tests against real Suricata 7 eve.json output captured from the lab
(fixtures/eve_sample.json: SQLi, SSH brute force, Nmap SYN scan, plus one
http and one stats record that must be ignored)."""
import json
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from shipper import alert_to_event, follow  # noqa: E402

SAMPLE = [json.loads(line) for line in (HERE / "fixtures" / "eve_sample.json").read_text().splitlines()]


def events():
    return [e for e in (alert_to_event(r) for r in SAMPLE) if e]


def test_only_alert_records_are_forwarded():
    assert len(events()) == 3


def test_sqli_alert_maps_to_evidence():
    sqli = next(e for e in events() if e["payload"]["signature_id"] == 9000020)
    assert sqli["event_meta"]["origin_module"] == "blue.ids.suricata"
    assert sqli["event_meta"]["event_type"] == "THREAT_DETECTED"
    assert sqli["event_meta"]["severity"] == "HIGH"
    assert sqli["context"]["mitre_attack_id"] == "T1190"
    assert sqli["context"]["related_ip"] == "127.0.0.1"
    assert sqli["payload"]["http_url"] == "/login"
    assert sqli["payload"]["tactic"] == "initial_access"


def test_mitre_ids_carried_for_every_alert():
    assert {e["context"]["mitre_attack_id"] for e in events()} == {"T1190", "T1110", "T1046"}


def test_origin_is_never_red():
    """Sensor output is evidence; core rejects red.* origins on that stream."""
    assert all(not e["event_meta"]["origin_module"].startswith("red.") for e in events())


def test_unknown_severity_defaults_low():
    rec = {"event_type": "alert", "alert": {"severity": 9}}
    assert alert_to_event(rec)["event_meta"]["severity"] == "LOW"


def test_follow_picks_up_appended_lines_and_late_file(tmp_path):
    path = tmp_path / "eve.json"
    got = []

    def reader():
        for line in follow(str(path), poll=0.02):
            got.append(line)
            if len(got) == 2:
                return

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    time.sleep(0.1)                      # file does not exist yet
    path.write_text("")                  # created empty
    time.sleep(0.1)
    with path.open("a") as f:
        f.write('{"a":1}\n')
        f.flush()
        time.sleep(0.05)
        f.write('{"b":2}\n')
    t.join(timeout=3)
    assert got == ['{"a":1}\n', '{"b":2}\n']
