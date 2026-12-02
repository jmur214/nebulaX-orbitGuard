"""CCSDS space-packet encode/decode for the Astra-1 flight computer (cFS).

Command layout follows NASA's reference ground tool (cFS-GroundSystem
MiniCmdUtil): a 6-byte CCSDS primary header + a 2-byte command secondary
header [function_code, xor_checksum]. Telemetry parsing reads the primary
header the same way cFE fills it.

Verified against the live flight software: an OUTPUT_ENABLE + three NO-OPs
drive CI_LAB's command counter from 0 to 3 in its housekeeping telemetry.
"""
from __future__ import annotations

from dataclasses import dataclass

# Message-ID bases (default, non-EDS cFS config).
CMD_MID_BASE = 0x1800
TLM_MID_BASE = 0x0800

# Lab app command MIDs (base | topic id).
TO_LAB_CMD_MID = CMD_MID_BASE | 0x80
CI_LAB_CMD_MID = CMD_MID_BASE | 0x84

# Telemetry APIDs (low 11 bits of the stream id).
CI_LAB_HK_APID = 0x084
TO_LAB_HK_APID = 0x080

# Function codes.
TO_LAB_NOOP_CC = 0
TO_LAB_OUTPUT_ENABLE_CC = 6
CI_LAB_NOOP_CC = 0

CMD_PORT = 1234   # CI_LAB command ingest
TLM_PORT = 2234   # TO_LAB telemetry output


def build_command(mid: int, function_code: int, payload: bytes = b"") -> bytes:
    """Encode a cFS command packet (MiniCmdUtil-compatible)."""
    if not 0 <= function_code <= 0x7F:
        raise ValueError("function_code must be 0..127")
    pri = bytearray(6)
    pri[0:2] = mid.to_bytes(2, "big")          # stream id (MID)
    pri[2:4] = (0xC000).to_bytes(2, "big")     # seq flags = unsegmented, count 0
    total_len = len(pri) + 2 + len(payload)
    pri[4:6] = (total_len - 7).to_bytes(2, "big")
    sec = bytearray([function_code, 0])
    checksum = 0xFF
    for b in bytes(pri) + bytes(sec) + payload:
        checksum ^= b
    sec[1] = checksum
    return bytes(pri) + bytes(sec) + payload


def enable_telemetry_command(dest_ip: str) -> bytes:
    """TO_LAB OUTPUT_ENABLE — route telemetry to dest_ip (payload: char[16])."""
    return build_command(TO_LAB_CMD_MID, TO_LAB_OUTPUT_ENABLE_CC,
                         dest_ip.encode().ljust(16, b"\0")[:16])


def noop_command() -> bytes:
    """CI_LAB NO-OP — the simplest valid command; bumps the command counter."""
    return build_command(CI_LAB_CMD_MID, CI_LAB_NOOP_CC)


@dataclass(frozen=True)
class PacketHeader:
    apid: int
    has_secondary_header: bool
    is_command: bool
    sequence_count: int
    length_field: int

    @property
    def total_length(self) -> int:
        # CCSDS length field = (total octets) - 7.
        return self.length_field + 7


def parse_header(pkt: bytes) -> PacketHeader:
    """Parse a CCSDS primary header. Raises ValueError if too short."""
    if len(pkt) < 6:
        raise ValueError(f"packet too short: {len(pkt)} bytes")
    stream_id = int.from_bytes(pkt[0:2], "big")
    return PacketHeader(
        apid=stream_id & 0x07FF,
        has_secondary_header=bool((stream_id >> 11) & 0x1),
        is_command=bool((stream_id >> 12) & 0x1),
        sequence_count=int.from_bytes(pkt[2:4], "big") & 0x3FFF,
        length_field=int.from_bytes(pkt[4:6], "big"),
    )
