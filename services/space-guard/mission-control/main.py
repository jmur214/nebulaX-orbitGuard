"""Astra-1 Mission Control.

Talks to the cFS flight computer over UDP: enables telemetry, listens to the
downlink, tracks spacecraft health, and reconciles executed commands against
the commands it authorized. Unexplained commands -> a CRITICAL evidence event
(an attacker who reached the command port from a compromised ground host).

Forwards to the core EVIDENCE stream (Space Ops is a defender):
  - SPACECRAFT_TELEMETRY: periodic health summary
  - COMMAND_SENT:        each authorized command (the approved baseline)
  - THREAT_DETECTED:     unplanned-command alerts

Operator API (Flask):
  GET  /status            current health + counters
  GET  /commandlog        authorized commands this session
  POST /command {"type": "noop"}   send an authorized command
"""
import os
import socket
import threading
import time
from collections import deque
from datetime import datetime, timezone

import requests
from flask import Flask, jsonify, request

import ccsds
from telemetry import CiLabHousekeeping
from detector import CommandAuthorityMonitor
from orbit import Astra1Orbit

CORE_HOST = os.getenv("CORE_HOST", "nebulax-core")
INGEST_URL = f"http://{CORE_HOST}:8000/events/ingest"
SPACECRAFT_HOST = os.getenv("SPACECRAFT_HOST", "nebulax-spacecraft")
MC_BIND_IP = os.getenv("MC_BIND_IP", "0.0.0.0")
# IP the spacecraft should send telemetry back to (this container, as seen by it)
MC_ADVERTISED_IP = os.getenv("MC_ADVERTISED_IP", "nebulax-mission-control")
TELEMETRY_SUMMARY_SECONDS = int(os.getenv("TELEMETRY_SUMMARY_SECONDS", "15"))


class MissionControl:
    def __init__(self):
        self.cmd_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.tlm_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.tlm_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.tlm_sock.bind((MC_BIND_IP, ccsds.TLM_PORT))
        self.tlm_sock.settimeout(1.0)
        self.monitor = CommandAuthorityMonitor()
        self.command_log = deque(maxlen=500)
        self.streams_seen = set()
        self.last_hk = None
        self.lock = threading.Lock()
        self.running = True
        try:
            self.orbit = Astra1Orbit.load()
        except Exception as e:   # bad TLE should not stop commanding/telemetry
            print(f" [!] orbit unavailable: {e}")
            self.orbit = None

    # -- commanding ----------------------------------------------------------
    def _send(self, packet: bytes):
        self.cmd_sock.sendto(packet, (self._resolve(SPACECRAFT_HOST), ccsds.CMD_PORT))

    @staticmethod
    def _resolve(host: str) -> str:
        try:
            return socket.gethostbyname(host)
        except socket.gaierror:
            return host

    def enable_telemetry(self):
        ip = self._resolve(MC_ADVERTISED_IP)
        self._send(ccsds.enable_telemetry_command(ip))

    def send_authorized_noop(self, operator="mission-control"):
        with self.lock:
            self._send(ccsds.noop_command())
            self.monitor.record_authorized_command()
            entry = {"ts": _now(), "command": "CI_LAB_NOOP", "operator": operator}
            self.command_log.append(entry)
        post_event(_command_event(entry))
        return entry

    # -- telemetry loop ------------------------------------------------------
    def telemetry_loop(self):
        while self.running:
            try:
                pkt, _ = self.tlm_sock.recvfrom(4096)
            except socket.timeout:
                continue
            try:
                hdr = ccsds.parse_header(pkt)
            except ValueError:
                continue
            self.streams_seen.add(hdr.apid)
            if hdr.apid == ccsds.CI_LAB_HK_APID:
                self._handle_ci_lab_hk(pkt)

    def _handle_ci_lab_hk(self, pkt: bytes):
        try:
            hk = CiLabHousekeeping.decode(pkt)
        except ValueError:
            return
        with self.lock:
            self.last_hk = hk
            alert = self.monitor.observe_counter(hk.command_counter)
        if alert:
            print(f" [!!] UNAUTHORIZED COMMAND: {alert.unexplained} unexplained "
                  f"(executed {alert.observed_executed}, authorized {alert.authorized})")
            post_event(alert.to_event())

    def summary_loop(self):
        while self.running:
            time.sleep(TELEMETRY_SUMMARY_SECONDS)
            with self.lock:
                hk = self.last_hk
                streams = len(self.streams_seen)
            if hk is None:
                continue
            payload = {
                "link": "UP" if streams else "DOWN",
                "telemetry_streams": streams,
                "command_counter": hk.command_counter,
                "command_error_counter": hk.command_error_counter,
            }
            if self.orbit is not None:
                try:
                    payload["orbit"] = self.orbit.status()
                except Exception:
                    pass
            post_event({
                "event_meta": {
                    "origin_module": "space.mission-control",
                    "event_type": "SPACECRAFT_TELEMETRY",
                    "severity": "INFO",
                    "classification": "SIMULATION",
                },
                "context": {"related_asset_id": "ASTRA-1"},
                "payload": payload,
            })

    def status(self):
        with self.lock:
            hk = self.last_hk
            return {
                "spacecraft": "ASTRA-1",
                "link": "UP" if self.streams_seen else "DOWN",
                "telemetry_streams": len(self.streams_seen),
                "command_counter": hk.command_counter if hk else None,
                "command_error_counter": hk.command_error_counter if hk else None,
                "authorized_commands": len(self.command_log),
                "unplanned_command_alerts": len(self.monitor.history),
            }


def _now():
    return datetime.now(timezone.utc).isoformat()


def _command_event(entry):
    return {
        "event_meta": {
            "origin_module": "space.mission-control",
            "event_type": "COMMAND_SENT",
            "severity": "INFO",
            "classification": "SIMULATION",
        },
        "context": {"related_asset_id": "ASTRA-1"},
        "payload": entry,
    }


def post_event(event):
    try:
        requests.post(INGEST_URL, json=event, timeout=3)
    except requests.RequestException as e:
        print(f" [!] core post failed: {e}")


def create_app(mc: MissionControl):
    app = Flask(__name__)

    @app.get("/status")
    def status():
        s = mc.status()
        if mc.orbit is not None:
            try:
                s["orbit"] = mc.orbit.status()
            except Exception:
                pass
        return jsonify(s)

    @app.get("/commandlog")
    def commandlog():
        with mc.lock:
            return jsonify(list(mc.command_log))

    @app.post("/command")
    def command():
        body = request.get_json(silent=True) or {}
        if body.get("type") != "noop":
            return jsonify({"error": "unsupported command type"}), 400
        return jsonify(mc.send_authorized_noop(operator=body.get("operator", "api")))

    return app


def main():
    mc = MissionControl()
    print(f" [ Mission Control ] Astra-1 — spacecraft {SPACECRAFT_HOST}, core {CORE_HOST}")
    threading.Thread(target=mc.telemetry_loop, daemon=True).start()
    threading.Thread(target=mc.summary_loop, daemon=True).start()

    # Enable the downlink; retry until telemetry appears.
    for _ in range(30):
        mc.enable_telemetry()
        time.sleep(2)
        if mc.streams_seen:
            print(f" [ Mission Control ] downlink up — {len(mc.streams_seen)} streams")
            break
    else:
        print(" [!] no telemetry yet; continuing to listen")

    api_port = int(os.getenv("MC_API_PORT", "8000"))
    create_app(mc).run(host="0.0.0.0", port=api_port, threaded=True)


if __name__ == "__main__":
    main()
