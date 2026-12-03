"""Adversary planner — a stateful operator, not a coin flip.

Walks a kill chain (recon -> initial access -> objective) under an adversary
profile that shapes cadence, persistence, and goal. Reacts to being contained
(repeated failures) by pivoting or backing off. Pure logic so it can be
unit-tested; attack-engine executes the actions it returns.

Stages map to MITRE ATT&CK (enterprise) and, for the spacecraft, ATT&CK for ICS.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum
from typing import List, Optional


class Stage(str, Enum):
    RECON = "recon"
    INITIAL_ACCESS = "initial_access"
    OBJECTIVE = "objective"
    CONTAINED = "contained"


class ActionType(str, Enum):
    RECON_SCAN = "recon_scan"        # T1046
    SSH_BRUTE = "ssh_brute"          # T1110
    WEB_SQLI = "web_sqli"            # T1190
    EXFIL = "exfil"                  # T1041
    SAT_COMMAND = "sat_command"      # T0855 (ICS)
    WAIT = "wait"                    # back off


TECHNIQUE = {
    ActionType.RECON_SCAN: "T1046",
    ActionType.SSH_BRUTE: "T1110",
    ActionType.WEB_SQLI: "T1190",
    ActionType.EXFIL: "T1041",
    ActionType.SAT_COMMAND: "T0855",
    ActionType.WAIT: None,
}


@dataclass(frozen=True)
class Action:
    type: ActionType
    stage: Stage
    technique: Optional[str]


# Profiles: cadence (seconds between actions), how many failures before the
# operator concludes it is contained, and whether its objective is the
# spacecraft (cross-domain) or data theft.
@dataclass(frozen=True)
class Profile:
    name: str
    min_delay: float
    max_delay: float
    contain_threshold: int      # consecutive failures that signal containment
    goes_for_spacecraft: bool
    backs_off_when_contained: bool


PROFILES = {
    "noisy": Profile("noisy", 3, 6, 6, False, False),          # fast, persistent, loud
    "stealthy": Profile("stealthy", 15, 40, 2, False, True),   # slow, quits when caught
    "state_actor": Profile("state_actor", 8, 15, 4, True, True),  # patient, wants the satellite
}
DEFAULT_PROFILE = "noisy"


class AdversaryPlanner:
    def __init__(self, profile_name: str = DEFAULT_PROFILE, *,
                 spacecraft_available: bool = False, rng: Optional[random.Random] = None):
        self.profile = PROFILES.get(profile_name, PROFILES[DEFAULT_PROFILE])
        self.spacecraft_available = spacecraft_available
        self.rng = rng or random.Random()
        self.stage = Stage.RECON
        self.recon_done = 0
        self.has_access = False
        self.consecutive_failures = 0
        self.contained = False
        self.history: List[Action] = []

    # -- planning ------------------------------------------------------------
    def next_action(self) -> Action:
        action = self._decide()
        self.history.append(action)
        return action

    def _decide(self) -> Action:
        if self.contained:
            # Stealthy/state actors go quiet; a noisy one keeps hammering.
            if self.profile.backs_off_when_contained:
                return Action(ActionType.WAIT, Stage.CONTAINED, None)
            return self._attack_action()  # keep trying from the same (blocked) source

        if self.stage is Stage.RECON:
            self.recon_done += 1
            if self.recon_done >= 1:
                self.stage = Stage.INITIAL_ACCESS
            return Action(ActionType.RECON_SCAN, Stage.RECON, TECHNIQUE[ActionType.RECON_SCAN])

        if self.stage is Stage.INITIAL_ACCESS:
            return self._attack_action()

        # OBJECTIVE
        if self.profile.goes_for_spacecraft and self.spacecraft_available:
            return Action(ActionType.SAT_COMMAND, Stage.OBJECTIVE, TECHNIQUE[ActionType.SAT_COMMAND])
        return Action(ActionType.EXFIL, Stage.OBJECTIVE, TECHNIQUE[ActionType.EXFIL])

    def _attack_action(self) -> Action:
        kind = self.rng.choice([ActionType.SSH_BRUTE, ActionType.WEB_SQLI])
        return Action(kind, self.stage if self.stage != Stage.CONTAINED else Stage.INITIAL_ACCESS,
                      TECHNIQUE[kind])

    # -- feedback ------------------------------------------------------------
    def record_result(self, action: Action, success: bool) -> None:
        if success:
            self.consecutive_failures = 0
            if action.type in (ActionType.SSH_BRUTE, ActionType.WEB_SQLI):
                self.has_access = True
                self.stage = Stage.OBJECTIVE
            return
        # failure
        if action.type is ActionType.WAIT:
            return
        self.consecutive_failures += 1
        if self.consecutive_failures >= self.profile.contain_threshold:
            self.contained = True
            self.stage = Stage.CONTAINED

    def delay(self) -> float:
        return self.rng.uniform(self.profile.min_delay, self.profile.max_delay)
