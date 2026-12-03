"""Spacecraft simulator tests.

Covers the wire-format compatibility with the real flight software, and the
end-to-end command/telemetry/attack-detection loop with mission control — the
same scenario the gated cFS integration proves, but runnable anywhere.
"""
import importlib.util
import socket
import sys
import threading
import time
from pathlib import Path

import pytest

SIM_DIR = Path(__file__).resolve().parents[1]
MC_DIR = SIM_DIR.parent / "mission-control"

# Both services have a main.py, so load the sim's by path under a unique name;
# pull ccsds/telemetry/detector from mission-control (no name clash there).
_spec = importlib.util.spec_from_file_location("spacecraft_sim_main", SIM_DIR / "main.py")
sim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sim)

sys.path.insert(0, str(MC_DIR))
import ccsds  # noqa: E402
from telemetry import CiLabHousekeeping  # noqa: E402
from detector import CommandAuthorityMonitor  # noqa: E402


# --- wire format compatibility -------------------------------------------

def test_hk_packet_matches_flight_software_layout():
    pkt = sim.build_ci_lab_hk(command_counter=3, error_counter=1, seq=2)
    assert len(pkt) == 28
    hk = CiLabHousekeeping.decode(pkt)          # mission-control's real decoder
    assert hk.command_counter == 3
    assert hk.command_error_counter == 1
    hdr = ccsds.parse_header(pkt)
    assert hdr.apid == ccsds.CI_LAB_HK_APID
    assert hdr.has_secondary_header is True
    assert hdr.total_length == 28


def test_counter_wraps_at_256():
    pkt = sim.build_ci_lab_hk(command_counter=256, error_counter=0, seq=1)
    assert CiLabHousekeeping.decode(pkt).command_counter == 0


# --- end-to-end loop ------------------------------------------------------

@pytest.fixture
def running_sim():
    try:
        sc = sim.Spacecraft()
    except OSError as e:
        pytest.skip(f"cannot bind sim ports: {e}")
    threading.Thread(target=sc.command_loop, daemon=True).start()
    threading.Thread(target=sc.telemetry_loop, daemon=True).start()
    time.sleep(0.2)
    yield sc


def _mc_sockets():
    tlm = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    tlm.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    tlm.bind(("127.0.0.1", ccsds.TLM_PORT))
    tlm.settimeout(0.5)
    cmd = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    return tlm, cmd


def _pump(tlm, monitor, seconds):
    end = time.time() + seconds
    streams = set()
    while time.time() < end:
        try:
            pkt, _ = tlm.recvfrom(4096)
        except socket.timeout:
            continue
        hdr = ccsds.parse_header(pkt)
        streams.add(hdr.apid)
        if hdr.apid == ccsds.CI_LAB_HK_APID:
            monitor.observe_counter(CiLabHousekeeping.decode(pkt).command_counter)
    return streams


def test_authorized_vs_unauthorized_against_sim(running_sim):
    tlm, cmd = _mc_sockets()
    monitor = CommandAuthorityMonitor()
    try:
        cmd.sendto(ccsds.enable_telemetry_command("127.0.0.1"), ("127.0.0.1", ccsds.CMD_PORT))
        streams = _pump(tlm, monitor, 2)
        assert ccsds.CI_LAB_HK_APID in streams, "no telemetry from sim"
        assert len(monitor.history) == 0

        # authorized command through "mission control"
        cmd.sendto(ccsds.noop_command(), ("127.0.0.1", ccsds.CMD_PORT))
        monitor.record_authorized_command()
        _pump(tlm, monitor, 2)
        assert len(monitor.history) == 0, "authorized command wrongly flagged"

        # unauthorized commands straight to the command port
        cmd.sendto(ccsds.noop_command(), ("127.0.0.1", ccsds.CMD_PORT))
        cmd.sendto(ccsds.noop_command(), ("127.0.0.1", ccsds.CMD_PORT))
        _pump(tlm, monitor, 3)
        assert monitor.history, "unauthorized command not detected"
        assert monitor.history[-1].unexplained >= 1
    finally:
        tlm.close()
        cmd.close()
