"""Unplanned-command detection for Astra-1.

The core cyber->space link: mission control is the only authorized commander,
so it knows exactly how many commands it has sent. The flight software reports
how many commands it has *executed* (CI_LAB command counter in telemetry). If
the spacecraft executed more commands than mission control authorized, someone
else commanded it — e.g. an attacker who reached the command port from a
compromised ground host.

This mirrors the evidence-vs-ground-truth principle in the space domain: we
never see the attacker's packet, we infer the unauthorized command from the
spacecraft's own telemetry.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from telemetry import counter_delta


@dataclass
class UnplannedCommandAlert:
    observed_executed: int     # commands executed per telemetry, this interval
    authorized: int            # commands mission control sent, this interval
    unexplained: int           # observed - authorized (> 0)
    command_counter: int       # absolute counter value at detection

    def to_event(self) -> dict:
        return {
            "event_meta": {
                "origin_module": "space.mission-control",
                "event_type": "THREAT_DETECTED",
                "severity": "CRITICAL",
                "classification": "SIMULATION",
            },
            "context": {
                "related_asset_id": "ASTRA-1",
                # MITRE ATT&CK for ICS: unauthorized command message.
                "mitre_attack_id": "T0855",
            },
            "payload": {
                "rule_id": "SPACE-001",
                "alert_title": "Unauthorized spacecraft command",
                "description": (
                    f"Astra-1 executed {self.observed_executed} command(s) but "
                    f"mission control authorized {self.authorized}; "
                    f"{self.unexplained} unexplained."
                ),
                "unexplained_commands": self.unexplained,
                "command_counter": self.command_counter,
            },
        }


@dataclass
class CommandAuthorityMonitor:
    """Reconcile executed-command telemetry against authorized commands.

    Call `record_authorized_command()` for each command mission control sends to
    CI_LAB, and `observe_counter()` on each CI_LAB housekeeping read. When the
    executed count outpaces authorizations, returns an alert.
    """
    _last_counter: Optional[int] = None
    _authorized_since_last: int = 0
    _initialized: bool = False
    history: List[UnplannedCommandAlert] = field(default_factory=list)

    def record_authorized_command(self, n: int = 1) -> None:
        self._authorized_since_last += n

    def observe_counter(self, command_counter: int) -> Optional[UnplannedCommandAlert]:
        # First read only establishes the baseline — the counter may already be
        # non-zero (e.g. the OUTPUT_ENABLE we sent at startup).
        if not self._initialized:
            self._last_counter = command_counter
            self._initialized = True
            self._authorized_since_last = 0
            return None

        executed = counter_delta(self._last_counter, command_counter)
        authorized = self._authorized_since_last
        self._last_counter = command_counter
        self._authorized_since_last = 0

        if executed > authorized:
            alert = UnplannedCommandAlert(
                observed_executed=executed,
                authorized=authorized,
                unexplained=executed - authorized,
                command_counter=command_counter,
            )
            self.history.append(alert)
            return alert
        return None
