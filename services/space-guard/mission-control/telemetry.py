"""Decode Astra-1 (cFS) housekeeping telemetry that Space Ops cares about.

Field offsets were established empirically against the pinned flight-software
build (see tests/fixtures/*.bin, captured live) rather than guessed, and are
guarded by the fixture regression tests.
"""
from __future__ import annotations

from dataclasses import dataclass

from ccsds import CI_LAB_HK_APID, parse_header

# CI_LAB housekeeping payload (CI_LAB_HkTlm_Payload_t): CommandCounter is the
# first payload field. Against the pinned build it lands at byte 16 of the
# packet (6-byte primary header + telemetry secondary header + alignment).
CI_LAB_CMD_COUNTER_OFFSET = 16
CI_LAB_CMD_ERR_COUNTER_OFFSET = 17


@dataclass(frozen=True)
class CiLabHousekeeping:
    command_counter: int        # wraps at 256 (uint8 in the flight software)
    command_error_counter: int

    @classmethod
    def decode(cls, pkt: bytes) -> "CiLabHousekeeping":
        hdr = parse_header(pkt)
        if hdr.apid != CI_LAB_HK_APID:
            raise ValueError(f"not a CI_LAB HK packet (apid={hdr.apid:#05x})")
        if len(pkt) <= CI_LAB_CMD_ERR_COUNTER_OFFSET:
            raise ValueError("CI_LAB HK packet truncated")
        return cls(
            command_counter=pkt[CI_LAB_CMD_COUNTER_OFFSET],
            command_error_counter=pkt[CI_LAB_CMD_ERR_COUNTER_OFFSET],
        )


def counter_delta(previous: int, current: int) -> int:
    """Commands executed between two counter reads, handling the uint8 wrap."""
    return (current - previous) % 256
