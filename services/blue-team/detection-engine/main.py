"""Blue Sentinel — correlates EVIDENCE into alerts.

Reads only the evidence stream (GET /events/recent). It cannot see what the red
team actually did; it has to infer attacks from victim-side logs and sensor
alerts, like a real SOC. Rules live in rules.py.
"""
import os
import time

import requests

from rules import DetectionEngine, Evidence

CORE_HOST = os.getenv("CORE_HOST", "nebulax-core")
BASE_URL = f"http://{CORE_HOST}:8000"
POLL_SECONDS = float(os.getenv("POLL_SECONDS", "2"))
FETCH_LIMIT = int(os.getenv("FETCH_LIMIT", "200"))
# Automatically contain the source IP on a serious detection (the response
# action). Set AUTO_CONTAIN=false to alert-only.
AUTO_CONTAIN = os.getenv("AUTO_CONTAIN", "true").lower() == "true"
CONTAIN_SEVERITIES = {"HIGH", "CRITICAL"}


def fetch_evidence():
    resp = requests.get(f"{BASE_URL}/events/recent",
                        params={"limit": FETCH_LIMIT}, timeout=3)
    resp.raise_for_status()
    rows = [Evidence.from_api(r) for r in resp.json()]
    return [r for r in rows if r is not None]


def contain(alert):
    """Response action: ask core to block the offending source IP."""
    if not (AUTO_CONTAIN and alert.related_ip and alert.severity in CONTAIN_SEVERITIES):
        return
    try:
        requests.post(f"{BASE_URL}/defense/block", timeout=3, json={
            "ip": alert.related_ip, "reason": alert.title,
            "rule_id": alert.rule_id, "by": "blue.responder",
        })
        print(f" [CONTAIN] blocked {alert.related_ip} ({alert.rule_id})")
    except requests.RequestException as e:
        print(f" [!] Containment failed: {e}")


def publish(alert):
    try:
        r = requests.post(f"{BASE_URL}/events/ingest", json=alert.to_event(), timeout=3)
        print(f" [ALERT {alert.rule_id}] {alert.title} — {alert.description} ({r.status_code})")
    except requests.RequestException as e:
        print(f" [!] Failed to publish alert: {e}")
    contain(alert)


def main():
    engine = DetectionEngine()
    print(f" [ Blue Sentinel ] Hunting in evidence stream at {BASE_URL}")
    while True:
        try:
            for alert in engine.ingest(fetch_evidence()):
                publish(alert)
        except requests.RequestException as e:
            print(f" [!] Evidence fetch failed: {e}")
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
