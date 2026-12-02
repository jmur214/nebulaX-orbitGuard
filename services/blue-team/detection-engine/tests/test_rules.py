"""Unit tests for blue-team correlation rules (pure logic, no network)."""
import sys
from datetime import datetime, timedelta
from pathlib import Path
from itertools import count

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rules import DetectionEngine, Evidence  # noqa: E402

T0 = datetime(2026, 12, 2, 12, 0, 0)
_ids = count()


def ev(event_type, seconds=0, ip="172.18.0.9", payload=None, origin="blue.honeypot.ssh"):
    return Evidence(
        id=f"e{next(_ids)}",
        timestamp=T0 + timedelta(seconds=seconds),
        event_type=event_type,
        origin_module=origin,
        related_ip=ip,
        asset="ASTRA-INTERNAL-SRV-01",
        payload=payload or {},
    )


def rule_ids(alerts):
    return [a.rule_id for a in alerts]


# --- brute force ------------------------------------------------------------

def test_brute_force_fires_at_threshold():
    eng = DetectionEngine()
    alerts = eng.ingest([ev("AUTH_FAILURE", s) for s in range(5)])
    assert rule_ids(alerts) == ["BF-001"]
    assert len(alerts[0].evidence_ids) == 5
    assert alerts[0].mitre_attack_id == "T1110"


def test_brute_force_below_threshold_is_quiet():
    eng = DetectionEngine()
    assert eng.ingest([ev("AUTH_FAILURE", s) for s in range(4)]) == []


def test_brute_force_spread_out_is_quiet():
    """5 failures over 5 minutes is not a burst."""
    eng = DetectionEngine()
    assert eng.ingest([ev("AUTH_FAILURE", s * 60) for s in range(5)]) == []


def test_brute_force_is_per_source():
    eng = DetectionEngine()
    mixed = [ev("AUTH_FAILURE", s, ip=f"10.0.0.{s % 5}") for s in range(10)]
    assert eng.ingest(mixed) == []


def test_brute_force_cooldown_suppresses_repeats():
    eng = DetectionEngine()
    first = eng.ingest([ev("AUTH_FAILURE", s) for s in range(5)])
    again = eng.ingest([ev("AUTH_FAILURE", 10 + s) for s in range(5)])
    assert rule_ids(first) == ["BF-001"]
    assert again == []
    later = eng.ingest([ev("AUTH_FAILURE", 400 + s) for s in range(5)])
    assert rule_ids(later) == ["BF-001"]


# --- login after failures -----------------------------------------------------

def test_success_after_failures_is_critical():
    eng = DetectionEngine()
    events = [ev("AUTH_FAILURE", s * 20) for s in range(3)] + [ev("AUTH_SUCCESS", 70)]
    alerts = eng.ingest(events)
    assert rule_ids(alerts) == ["AUTH-002"]
    assert alerts[0].severity == "CRITICAL"
    assert len(alerts[0].evidence_ids) == 4


def test_clean_login_is_not_flagged():
    eng = DetectionEngine()
    assert eng.ingest([ev("AUTH_SUCCESS", 0)]) == []


def test_old_failures_do_not_count():
    eng = DetectionEngine()
    events = [ev("AUTH_FAILURE", s) for s in range(3)] + [ev("AUTH_SUCCESS", 3600)]
    assert eng.ingest(events) == []


# --- commands on monitored host ---------------------------------------------

def test_command_execution_alerts_once_per_source():
    eng = DetectionEngine()
    cmds = [ev("COMMAND_EXECUTED", s, payload={"command": c})
            for s, c in enumerate(["whoami", "ls", "cat passwords.txt"])]
    alerts = eng.ingest(cmds)
    assert rule_ids(alerts) == ["EXEC-003"]


# --- web attacks --------------------------------------------------------------

def web(snippet, seconds=0, ip="172.18.0.7"):
    return ev("WEB_TRAFFIC", seconds, ip=ip, origin="target.public.web",
              payload={"endpoint": "/login", "payload_snippet": snippet})


def test_sqli_comment_bypass_detected():
    """The exact evidence the target logs when the SQLi bypass works."""
    alerts = DetectionEngine().ingest([web("Auth Success: admin' --")])
    assert rule_ids(alerts) == ["WEB-004"]
    assert "SQL injection" in alerts[0].title


def test_sqli_or_true_detected():
    assert rule_ids(DetectionEngine().ingest([web("username=' OR '1'='1")])) == ["WEB-004"]


def test_path_traversal_detected():
    alerts = DetectionEngine().ingest([web("file=../../../../etc/passwd")])
    assert "Path traversal" in alerts[0].title


def test_xss_detected():
    alerts = DetectionEngine().ingest([web("<script>alert(1)</script>")])
    assert "Cross-site scripting" in alerts[0].title


def test_normal_login_query_is_clean():
    normal = "Failed Query: SELECT * FROM users WHERE username='guest' AND password='nope'"
    assert DetectionEngine().ingest([web(normal)]) == []


def test_normal_page_view_is_clean():
    assert DetectionEngine().ingest([web(None)]) == []


# --- hygiene ------------------------------------------------------------------

def test_same_event_is_processed_once():
    eng = DetectionEngine()
    batch = [ev("AUTH_FAILURE", s) for s in range(5)]
    assert rule_ids(eng.ingest(batch)) == ["BF-001"]
    # Polling returns overlapping pages; re-delivered events must not count twice.
    assert eng.ingest(batch) == []


def test_alerts_are_not_treated_as_evidence():
    eng = DetectionEngine()
    alerts = [ev("THREAT_DETECTED", s, origin="blue.sentinel") for s in range(10)]
    assert eng.ingest(alerts) == []


def test_from_api_parses_core_rows():
    row = {
        "id": "abc", "timestamp": "2026-12-02T12:00:00.123456",
        "event_type": "AUTH_FAILURE", "origin_module": "blue.honeypot.ssh",
        "context": {"related_ip": "172.18.0.9", "related_asset_id": "SRV"},
        "payload": {"username": "root"},
    }
    e = Evidence.from_api(row)
    assert e.related_ip == "172.18.0.9" and e.timestamp.year == 2026


def test_from_api_rejects_garbage():
    assert Evidence.from_api({"id": "x"}) is None


def test_alert_event_shape_is_valid_evidence():
    alert = DetectionEngine().ingest([web("admin' --")])[0]
    body = alert.to_event()
    assert body["event_meta"]["origin_module"] == "blue.sentinel"
    assert body["event_meta"]["event_type"] == "THREAT_DETECTED"
    assert body["payload"]["action_taken"] == "ALERT_ONLY"
