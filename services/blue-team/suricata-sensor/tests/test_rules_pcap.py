"""Detection regression tests: replay captured lab traffic through Suricata
with the lab ruleset and assert exactly which rules fire.

  attack_ssh_bruteforce_and_sqli.pcap — 8 SSH password guesses + 3 SQLi logins
  recon_nmap_sV.pcap                   — nmap -sV against the lab port list
  benign_web_and_ssh.pcap              — page views, normal logins, one SSH login

Skipped when the `suricata` binary isn't installed (CI installs it).
"""
import collections
import json
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
RULES = HERE.parent / "rules" / "nebulax.rules"
PCAPS = HERE / "pcaps"

pytestmark = pytest.mark.skipif(shutil.which("suricata") is None,
                                reason="suricata not installed")


def run(pcap: str, tmp_path) -> collections.Counter:
    out = tmp_path / pcap
    out.mkdir()
    subprocess.run(
        ["suricata", "-r", str(PCAPS / pcap), "-S", str(RULES),
         "-l", str(out), "-k", "none"],
        check=True, capture_output=True, timeout=120,
    )
    sids = collections.Counter()
    for line in (out / "eve.json").read_text().splitlines():
        rec = json.loads(line)
        if rec.get("event_type") == "alert":
            sids[rec["alert"]["signature_id"]] += 1
    return sids


def test_ruleset_loads_cleanly(tmp_path):
    proc = subprocess.run(["suricata", "-T", "-S", str(RULES), "-l", str(tmp_path)],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_attack_capture(tmp_path):
    sids = run("attack_ssh_bruteforce_and_sqli.pcap", tmp_path)
    assert sids[9000011] == 1          # SSH brute-force burst (alert limited 1/min)
    assert sids[9000020] == 3          # one alert per SQLi login bypass
    assert set(sids) == {9000011, 9000020}


def test_recon_capture(tmp_path):
    sids = run("recon_nmap_sV.pcap", tmp_path)
    assert set(sids) == {9000001, 9000002}   # SYN scan fingerprint + version probe


def test_benign_capture_is_quiet(tmp_path):
    assert run("benign_web_and_ssh.pcap", tmp_path) == collections.Counter()
