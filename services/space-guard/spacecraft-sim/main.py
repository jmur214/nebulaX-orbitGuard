"""Astra-1 spacecraft simulator — a tiny stand-in for the cFS flight computer.

Speaks the same CCSDS wire protocol as the real thing (the layout mission
control and the detector rely on), so the full command/telemetry/attack-
detection scenario runs identically — but as a ~10 MB Python image instead of
building NASA cFS. Use this on a disk-constrained machine; switch to the real
`spacecraft` (cFS) service for full flight-software fidelity.

What it reproduces:
  - UDP 1234: accepts CCSDS commands. A command addressed to CI_LAB
    (MID 0x1884) increments the command counter, exactly like cFS's CI_LAB.
  - UDP 2234: after a TO_LAB OUTPUT_ENABLE (MID 0x1880, fn 6), streams
    CI_LAB housekeeping telemetry (APID 0x084) with the command counter at the
    same byte offset the real flight software uses (16).

It does NOT emulate cFS internals — only the observable command/telemetry
behavior the exercise needs.
"""
import os
import socket
import struct
import threading
import time

CMD_PORT = int(os.getenv("CMD_PORT", "1234"))
TLM_PORT = int(os.getenv("TLM_PORT", "2234"))
TLM_INTERVAL = float(os.getenv("TLM_INTERVAL", "1.0"))

CI_LAB_CMD_MID = 0x1884
TO_LAB_CMD_MID = 0x1880
TO_LAB_OUTPUT_ENABLE_CC = 6
CI_LAB_HK_STREAM_ID = 0x0884      # APID 0x084 + secondary-header flag


def build_ci_lab_hk(command_counter: int, error_counter: int, seq: int) -> bytes:
    """A 28-byte CI_LAB housekeeping packet matching the real flight software's
    layout: command counter at byte 16, error counter at 17."""
    pkt = bytearray(28)
    pkt[0:2] = struct.pack(">H", CI_LAB_HK_STREAM_ID)
    pkt[2:4] = struct.pack(">H", 0xC000 | (seq & 0x3FFF))   # seq flags + count
    pkt[4:6] = struct.pack(">H", len(pkt) - 7)              # CCSDS length field
    # bytes 6..11: telemetry time field (not used by the detector)
    pkt[6:12] = struct.pack(">IH", int(time.time()) & 0xFFFFFFFF, 0)
    pkt[16] = command_counter & 0xFF
    pkt[17] = error_counter & 0xFF
    return bytes(pkt)


class Spacecraft:
    def __init__(self):
        self.cmd_counter = 0
        self.err_counter = 0
        self.tlm_dest = None          # (ip, port) once output is enabled
        self.seq = 0
        self.lock = threading.Lock()
        # No SO_REUSEADDR: a second simulator binding the same command port
        # should fail loudly, not silently split the command stream (which would
        # corrupt the command counter).
        self.cmd_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.cmd_sock.bind(("0.0.0.0", CMD_PORT))
        self.tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def command_loop(self):
        print(f" [ Astra-1 SIM ] listening for commands on UDP {CMD_PORT}")
        while True:
            pkt, addr = self.cmd_sock.recvfrom(4096)
            if len(pkt) < 8:
                continue
            mid = struct.unpack(">H", pkt[0:2])[0]
            fn = pkt[6] & 0x7F
            with self.lock:
                if mid == TO_LAB_CMD_MID and fn == TO_LAB_OUTPUT_ENABLE_CC:
                    dest_ip = pkt[8:24].split(b"\x00")[0].decode(errors="ignore") or addr[0]
                    self.tlm_dest = (dest_ip, TLM_PORT)
                    print(f" [ Astra-1 SIM ] telemetry output enabled -> {dest_ip}:{TLM_PORT}")
                elif mid == CI_LAB_CMD_MID:
                    # Any command to the (unauthenticated) CI_LAB port executes.
                    self.cmd_counter = (self.cmd_counter + 1) & 0xFF
                    print(f" [ Astra-1 SIM ] command executed (counter={self.cmd_counter})")

    def telemetry_loop(self):
        while True:
            time.sleep(TLM_INTERVAL)
            with self.lock:
                dest = self.tlm_dest
                self.seq = (self.seq + 1) & 0x3FFF
                pkt = build_ci_lab_hk(self.cmd_counter, self.err_counter, self.seq)
            if dest:
                try:
                    self.tx.sendto(pkt, dest)
                except OSError:
                    pass


def main():
    sc = Spacecraft()
    threading.Thread(target=sc.telemetry_loop, daemon=True).start()
    sc.command_loop()


if __name__ == "__main__":
    main()
