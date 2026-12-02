"""Blue-team correlation rules over EVIDENCE events.

Input is what a defender can actually observe (victim-side logs, sensor
alerts). Red's ground truth is never visible here — see docs/VISION.md.

Pure logic, no I/O: `DetectionEngine.ingest(events)` returns new alerts, so the
rules can be unit-tested with synthetic evidence.
"""
from __future__ import annotations

import re
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Deque, Dict, Iterable, List, Optional, Tuple

# Event types this engine produces or that are already conclusions — never
# treated as raw evidence (prevents alert feedback loops).
CONCLUSION_TYPES = {"THREAT_DETECTED", "FORENSIC_CASE"}


@dataclass(frozen=True)
class Evidence:
    id: str
    timestamp: datetime
    event_type: str
    origin_module: str
    related_ip: Optional[str]
    asset: Optional[str]
    payload: dict

    @classmethod
    def from_api(cls, row: dict) -> Optional["Evidence"]:
        """Parse a row from GET /events/recent. Returns None if unusable."""
        try:
            ts = datetime.fromisoformat(str(row["timestamp"]).replace("Z", ""))
        except (KeyError, ValueError):
            return None
        ctx = row.get("context") or {}
        return cls(
            id=str(row.get("id")),
            timestamp=ts.replace(tzinfo=None),
            event_type=row.get("event_type") or "",
            origin_module=row.get("origin_module") or "",
            related_ip=ctx.get("related_ip"),
            asset=ctx.get("related_asset_id"),
            payload=row.get("payload") or {},
        )


@dataclass
class Alert:
    rule_id: str
    severity: str
    title: str
    description: str
    mitre_attack_id: str
    related_ip: Optional[str]
    asset: Optional[str]
    evidence_ids: List[str] = field(default_factory=list)

    def to_event(self) -> dict:
        return {
            "event_meta": {
                "origin_module": "blue.sentinel",
                "event_type": "THREAT_DETECTED",
                "severity": self.severity,
                "classification": "SIMULATION",
            },
            "context": {
                "related_ip": self.related_ip,
                "related_asset_id": self.asset,
                "mitre_attack_id": self.mitre_attack_id,
            },
            "payload": {
                "rule_id": self.rule_id,
                "alert_title": self.title,
                "description": self.description,
                "evidence_ids": self.evidence_ids,
                # Response actions arrive in VISION.md build step 3; until then
                # the sentinel only alerts, it does not claim to have blocked.
                "action_taken": "ALERT_ONLY",
            },
        }


# Indicators of common web-application attacks in request data, like a basic
# WAF signature set. Deliberately simple and explainable.
WEB_ATTACK_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("SQL injection", re.compile(
        r"('|%27)\s*(or|and)\s+['\d]"   # ' OR 1=1 / ' AND '1'='1
        r"|('|%27)\s*(--|#|/\*)"          # quote then comment: admin' --
        r"|union\s+select|;\s*drop\s", re.I)),
    ("Path traversal", re.compile(r"\.\./|\.\.%2f|%2e%2e/", re.I)),
    ("Cross-site scripting", re.compile(r"<\s*script|javascript:|onerror\s*=", re.I)),
]


class DetectionEngine:
    """Sliding-window correlation over a stream of evidence."""

    def __init__(
        self,
        brute_force_threshold: int = 5,
        brute_force_window: timedelta = timedelta(seconds=60),
        compromise_lookback: timedelta = timedelta(minutes=10),
        compromise_min_failures: int = 3,
        cooldown: timedelta = timedelta(minutes=5),
    ):
        self.bf_threshold = brute_force_threshold
        self.bf_window = brute_force_window
        self.compromise_lookback = compromise_lookback
        self.compromise_min_failures = compromise_min_failures
        self.cooldown = cooldown

        self._seen: set = set()
        self._failures: Dict[str, Deque[Evidence]] = defaultdict(deque)
        self._last_alert: Dict[Tuple[str, str], datetime] = {}

    # -- public --------------------------------------------------------------
    def ingest(self, events: Iterable[Evidence]) -> List[Alert]:
        alerts: List[Alert] = []
        for ev in sorted(events, key=lambda e: e.timestamp):
            if ev.id in self._seen or ev.event_type in CONCLUSION_TYPES:
                continue
            self._seen.add(ev.id)
            for alert in self._evaluate(ev):
                if self._should_emit(alert, ev.timestamp):
                    alerts.append(alert)
        return alerts

    # -- rules ---------------------------------------------------------------
    def _evaluate(self, ev: Evidence) -> List[Alert]:
        out: List[Alert] = []
        if ev.event_type == "AUTH_FAILURE" and ev.related_ip:
            out += self._rule_brute_force(ev)
        elif ev.event_type == "AUTH_SUCCESS" and ev.related_ip:
            out += self._rule_login_after_failures(ev)
        elif ev.event_type == "COMMAND_EXECUTED":
            out += self._rule_command_on_host(ev)
        elif ev.event_type == "WEB_TRAFFIC":
            out += self._rule_web_attack(ev)
        return out

    def _rule_brute_force(self, ev: Evidence) -> List[Alert]:
        window = self._failures[ev.related_ip]
        window.append(ev)
        self._prune(window, ev.timestamp - self.compromise_lookback)
        recent = [e for e in window if e.timestamp >= ev.timestamp - self.bf_window]
        if len(recent) < self.bf_threshold:
            return []
        return [Alert(
            rule_id="BF-001",
            severity="HIGH",
            title="Password brute force",
            description=(f"{len(recent)} failed logins from {ev.related_ip} within "
                         f"{int(self.bf_window.total_seconds())}s"),
            mitre_attack_id="T1110",
            related_ip=ev.related_ip,
            asset=ev.asset,
            evidence_ids=[e.id for e in recent],
        )]

    def _rule_login_after_failures(self, ev: Evidence) -> List[Alert]:
        window = self._failures.get(ev.related_ip, deque())
        self._prune(window, ev.timestamp - self.compromise_lookback)
        prior = [e for e in window if e.timestamp <= ev.timestamp]
        if len(prior) < self.compromise_min_failures:
            return []
        return [Alert(
            rule_id="AUTH-002",
            severity="CRITICAL",
            title="Successful login after repeated failures",
            description=(f"{ev.related_ip} logged in after {len(prior)} failed attempts — "
                         "likely compromised credentials"),
            mitre_attack_id="T1078",
            related_ip=ev.related_ip,
            asset=ev.asset,
            evidence_ids=[e.id for e in prior] + [ev.id],
        )]

    def _rule_command_on_host(self, ev: Evidence) -> List[Alert]:
        # Commands are only logged by systems where any interactive session is
        # suspicious (the honeypot). Aggregated per source via the cooldown.
        cmd = str(ev.payload.get("command", ""))[:80]
        return [Alert(
            rule_id="EXEC-003",
            severity="HIGH",
            title="Interactive commands on monitored host",
            description=f"Command execution from {ev.related_ip or 'unknown'}: {cmd!r}",
            mitre_attack_id="T1059",
            related_ip=ev.related_ip,
            asset=ev.asset,
            evidence_ids=[ev.id],
        )]

    def _rule_web_attack(self, ev: Evidence) -> List[Alert]:
        data = " ".join(str(ev.payload.get(k) or "") for k in
                        ("payload_snippet", "endpoint", "query"))
        for name, pattern in WEB_ATTACK_PATTERNS:
            if pattern.search(data):
                return [Alert(
                    rule_id="WEB-004",
                    severity="HIGH",
                    title=f"Web attack indicator: {name}",
                    description=(f"{name} pattern in request to "
                                 f"{ev.payload.get('endpoint', '?')} from {ev.related_ip or 'unknown'}"),
                    mitre_attack_id="T1190",
                    related_ip=ev.related_ip,
                    asset=ev.asset,
                    evidence_ids=[ev.id],
                )]
        return []

    # -- helpers -------------------------------------------------------------
    @staticmethod
    def _prune(window: Deque[Evidence], cutoff: datetime) -> None:
        while window and window[0].timestamp < cutoff:
            window.popleft()

    def _should_emit(self, alert: Alert, now: datetime) -> bool:
        key = (alert.rule_id, alert.related_ip or "")
        last = self._last_alert.get(key)
        if last and now - last < self.cooldown:
            return False
        self._last_alert[key] = now
        return True
