"""Mission-control unit tests.

The telemetry fixtures (fixtures/ci_lab_hk_*.bin) are real CI_LAB housekeeping
packets captured from the live flight software: `_before` at command counter 0,
`_after` following three NO-OP commands.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import ccsds  # noqa: E402
from telemetry import CiLabHousekeeping, counter_delta  # noqa: E402
from detector import CommandAuthorityMonitor  # noqa: E402

BEFORE = (HERE / "fixtures" / "ci_lab_hk_before.bin").read_bytes()
AFTER = (HERE / "fixtures" / "ci_lab_hk_after.bin").read_bytes()


# --- command encoding (NASA MiniCmdUtil layout) ---------------------------

def test_noop_command_bytes():
    pkt = ccsds.noop_command()
    assert pkt[0:2] == (0x1884).to_bytes(2, "big")   # CI_LAB cmd MID
    assert pkt[2:4] == b"\xc0\x00"                    # seq flags
    assert len(pkt) == 8                              # 6 pri + 2 sec, no payload
    # XOR checksum over the whole packet (with checksum byte 0) is self-consistent
    chk = 0xFF
    body = bytearray(pkt); body[7] = 0
    for b in body:
        chk ^= b
    assert chk == pkt[7]


def test_enable_telemetry_payload_is_16_byte_ip():
    pkt = ccsds.enable_telemetry_command("127.0.0.1")
    assert pkt[0:2] == (0x1880).to_bytes(2, "big")   # TO_LAB cmd MID
    assert pkt[6] == ccsds.TO_LAB_OUTPUT_ENABLE_CC
    assert pkt[8:] == b"127.0.0.1".ljust(16, b"\0")


def test_function_code_bounds():
    import pytest
    with pytest.raises(ValueError):
        ccsds.build_command(0x1884, 200)


# --- header parsing -------------------------------------------------------

def test_parse_real_hk_header():
    hdr = ccsds.parse_header(BEFORE)
    assert hdr.apid == ccsds.CI_LAB_HK_APID
    assert hdr.has_secondary_header is True
    assert hdr.total_length == len(BEFORE)


def test_parse_rejects_short_packet():
    import pytest
    with pytest.raises(ValueError):
        ccsds.parse_header(b"\x00\x01\x02")


# --- telemetry decode (real packets) --------------------------------------

def test_decode_counter_before_and_after():
    assert CiLabHousekeeping.decode(BEFORE).command_counter == 0
    assert CiLabHousekeeping.decode(AFTER).command_counter == 3


def test_three_noops_moved_the_counter_by_three():
    before = CiLabHousekeeping.decode(BEFORE).command_counter
    after = CiLabHousekeeping.decode(AFTER).command_counter
    assert counter_delta(before, after) == 3


def test_counter_delta_wraps_at_256():
    assert counter_delta(254, 1) == 3
    assert counter_delta(0, 0) == 0


def test_decode_rejects_wrong_apid():
    import pytest
    tlm = ccsds.build_command(0x0999, 0)  # arbitrary non-CI_LAB packet
    with pytest.raises(ValueError):
        CiLabHousekeeping.decode(tlm)


# --- unplanned-command detector -------------------------------------------

def test_baseline_read_never_alerts():
    mon = CommandAuthorityMonitor()
    assert mon.observe_counter(5) is None      # first read just sets baseline


def test_authorized_commands_do_not_alert():
    mon = CommandAuthorityMonitor()
    mon.observe_counter(0)
    mon.record_authorized_command()
    mon.record_authorized_command()
    assert mon.observe_counter(2) is None      # 2 executed, 2 authorized


def test_unauthorized_command_alerts():
    """Replays the real scenario: counter jumps by 3 but only 1 was authorized."""
    mon = CommandAuthorityMonitor()
    mon.observe_counter(CiLabHousekeeping.decode(BEFORE).command_counter)  # 0
    mon.record_authorized_command()                                        # we sent 1
    alert = mon.observe_counter(CiLabHousekeeping.decode(AFTER).command_counter)  # 3
    assert alert is not None
    assert alert.observed_executed == 3
    assert alert.authorized == 1
    assert alert.unexplained == 2
    ev = alert.to_event()
    assert ev["event_meta"]["event_type"] == "THREAT_DETECTED"
    assert ev["event_meta"]["severity"] == "CRITICAL"
    assert ev["context"]["mitre_attack_id"] == "T0855"
    assert ev["payload"]["unexplained_commands"] == 2


def test_counter_resets_each_interval():
    mon = CommandAuthorityMonitor()
    mon.observe_counter(0)
    mon.record_authorized_command()
    assert mon.observe_counter(1) is None
    # next interval: an unauthorized command with no authorization recorded
    alert = mon.observe_counter(2)
    assert alert is not None and alert.unexplained == 1
