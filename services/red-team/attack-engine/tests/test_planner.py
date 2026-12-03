"""Adversary planner — kill-chain progression, profiles, and reaction to
containment. Deterministic via a seeded RNG."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from planner import AdversaryPlanner, ActionType, Stage, PROFILES  # noqa: E402


def planner(profile="noisy", spacecraft=False, seed=0):
    return AdversaryPlanner(profile, spacecraft_available=spacecraft, rng=random.Random(seed))


def test_starts_with_recon():
    p = planner()
    a = p.next_action()
    assert a.type is ActionType.RECON_SCAN and a.technique == "T1046"


def test_progresses_recon_to_initial_access():
    p = planner()
    p.next_action()                       # recon
    a = p.next_action()                   # initial access
    assert a.stage is Stage.INITIAL_ACCESS
    assert a.type in (ActionType.SSH_BRUTE, ActionType.WEB_SQLI)


def test_success_advances_to_objective():
    p = planner(profile="noisy")
    p.next_action()                       # recon
    access = p.next_action()              # initial access attempt
    p.record_result(access, success=True)
    obj = p.next_action()
    assert obj.stage is Stage.OBJECTIVE
    assert obj.type is ActionType.EXFIL   # noisy -> data theft, not the satellite


def test_state_actor_goes_for_the_spacecraft():
    p = planner(profile="state_actor", spacecraft=True)
    p.next_action()                       # recon
    access = p.next_action()
    p.record_result(access, success=True)
    obj = p.next_action()
    assert obj.type is ActionType.SAT_COMMAND and obj.technique == "T0855"


def test_state_actor_without_spacecraft_falls_back_to_exfil():
    p = planner(profile="state_actor", spacecraft=False)
    p.next_action(); access = p.next_action()
    p.record_result(access, success=True)
    assert p.next_action().type is ActionType.EXFIL


def test_stealthy_backs_off_when_contained():
    p = planner(profile="stealthy")
    p.next_action()                       # recon
    # two failures hit the stealthy containment threshold (2)
    for _ in range(2):
        a = p.next_action()
        p.record_result(a, success=False)
    assert p.contained is True
    assert p.next_action().type is ActionType.WAIT


def test_noisy_keeps_attacking_when_contained():
    p = planner(profile="noisy")
    p.next_action()
    for _ in range(PROFILES["noisy"].contain_threshold):
        a = p.next_action()
        p.record_result(a, success=False)
    assert p.contained is True
    # noisy does not back off: it keeps sending attack actions
    assert p.next_action().type in (ActionType.SSH_BRUTE, ActionType.WEB_SQLI)


def test_stealthy_is_slower_than_noisy():
    slow = planner("stealthy").delay()
    fast = planner("noisy").delay()
    assert PROFILES["stealthy"].min_delay > PROFILES["noisy"].max_delay
    assert slow > fast


def test_unknown_profile_falls_back_to_default():
    p = AdversaryPlanner("does-not-exist", rng=random.Random(1))
    assert p.profile.name == "noisy"
