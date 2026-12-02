"""Live integration: mission control vs. the real cFS flight software.

Gated — only runs when CFS_EXE_DIR points at a built cFS exe directory
(containing core-cpu1). The spacecraft CI job builds cFS, raises the POSIX
mqueue limit, and sets CFS_EXE_DIR. Skipped everywhere else.

Proves the cyber->space chain end to end: an authorized command reconciles
cleanly, and a command injected straight to the spacecraft port (an attacker on
a compromised ground host) is caught from telemetry alone.
"""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ccsds  # noqa: E402

CFS_EXE_DIR = os.getenv("CFS_EXE_DIR")
pytestmark = pytest.mark.skipif(
    not (CFS_EXE_DIR and (Path(CFS_EXE_DIR) / "core-cpu1").exists()),
    reason="CFS_EXE_DIR with a built core-cpu1 not available",
)


@pytest.fixture
def cfs():
    proc = subprocess.Popen(["./core-cpu1"], cwd=CFS_EXE_DIR,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    time.sleep(5)  # let CFE reach OPERATIONAL
    assert proc.poll() is None, "cFS exited during startup (mqueue limit raised?)"
    yield proc
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def _pump(mc, seconds):
    end = time.time() + seconds
    while time.time() < end:
        try:
            pkt, _ = mc.tlm_sock.recvfrom(4096)
        except socket.timeout:
            continue
        hdr = ccsds.parse_header(pkt)
        mc.streams_seen.add(hdr.apid)
        if hdr.apid == ccsds.CI_LAB_HK_APID:
            mc._handle_ci_lab_hk(pkt)


def test_authorized_vs_unauthorized(cfs, monkeypatch):
    monkeypatch.setenv("SPACECRAFT_HOST", "127.0.0.1")
    monkeypatch.setenv("MC_ADVERTISED_IP", "127.0.0.1")
    monkeypatch.setenv("CORE_HOST", "127.0.0.1")   # core posts fail quietly
    import importlib
    import main as mc_main
    importlib.reload(mc_main)

    mc = mc_main.MissionControl()
    for _ in range(10):
        mc.enable_telemetry(); time.sleep(1); _pump(mc, 1)
        if mc.streams_seen:
            break
    assert mc.streams_seen, "no telemetry downlink established"
    _pump(mc, 3)                         # baseline the command counter
    assert len(mc.monitor.history) == 0

    # Authorized command through mission control reconciles cleanly.
    mc.send_authorized_noop()
    _pump(mc, 3)
    assert len(mc.monitor.history) == 0, "authorized command wrongly flagged"

    # Unauthorized commands straight to the spacecraft port must be detected.
    attacker = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    attacker.sendto(ccsds.noop_command(), ("127.0.0.1", ccsds.CMD_PORT))
    attacker.sendto(ccsds.noop_command(), ("127.0.0.1", ccsds.CMD_PORT))
    _pump(mc, 4)

    assert mc.monitor.history, "unauthorized command NOT detected"
    assert mc.monitor.history[-1].unexplained >= 1
