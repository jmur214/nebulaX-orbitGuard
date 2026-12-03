import socket
import threading
import time
import paramiko
import requests

import os

# CONFIGURATION
# We connect to the Core via the host gateway
CORE_HOST = os.getenv("CORE_HOST", "nebulax-core")
CORE_BASE = f"http://{CORE_HOST}:8000"
CORE_API_URL = f"{CORE_BASE}/events/ingest"
HOST_KEY_PATH = 'server.key'
SSH_PORT = 2222 # Internal port

# --- CONTAINMENT ENFORCEMENT ---
# Poll core's blocklist; drop connections from a contained source IP so blue's
# response action is real (the attacker's sessions stop landing after a block).
_blocklist = set()


def _poll_blocklist():
    while True:
        try:
            r = requests.get(f"{CORE_BASE}/defense/blocklist", timeout=2)
            if r.status_code == 200:
                global _blocklist
                _blocklist = set(r.json().get("blocked", []))
        except requests.RequestException:
            pass
        time.sleep(3)

# Weak credentials this decoy server accepts (user:pass,user:pass). Everything
# else is rejected, so the evidence it emits is truthful: a failure is a
# failure, and a success means an attacker really got in.
ACCEPTED_CREDENTIALS = {
    tuple(pair.split(":", 1))
    for pair in os.getenv(
        "HONEYPOT_ACCEPT", "admin:admin,root:password,support:password123"
    ).split(",")
    if ":" in pair
}

# The "Fake" Filesystem
FAKE_FILES = {
    "ls": "confidential_project_x.pdf  passwords.txt  salary_data.csv",
    "pwd": "/home/admin",
    "whoami": "admin"
}

def log_event(event_type, severity, payload, related_ip):
    """
    Send intelligence to NebulaX Core
    """
    event = {
        "event_meta": {
            "origin_module": "blue.honeypot.ssh",
            "event_type": event_type,
            "severity": severity,
            "classification": "SIMULATION"
        },
        "context": {
            "related_ip": related_ip,
            "related_asset_id": "ASTRA-INTERNAL-SRV-01",
            "mitre_attack_id": "T1078" # Valid Accounts
        },
        "payload": payload
    }
    try:
        requests.post(CORE_API_URL, json=event, timeout=2)
    except Exception as e:
        print(f" [!] Failed to log to Core: {e}")

class HoneyServer(paramiko.ServerInterface):
    def __init__(self, client_ip):
        self.client_ip = client_ip
        self.event = threading.Event()

    def check_channel_request(self, kind, chanid):
        if kind == 'session':
            return paramiko.OPEN_SUCCEEDED
        return paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

    def check_auth_password(self, username, password):
        # LOG THE ATTEMPT
        print(f" [*] Auth Attempt: {username}:{password} from {self.client_ip}")
        
        if (username, password) in ACCEPTED_CREDENTIALS:
            log_event(
                "AUTH_SUCCESS",
                "CRITICAL",
                {"username": username, "status": "ACCEPTED"},
                self.client_ip
            )
            return paramiko.AUTH_SUCCESSFUL

        log_event(
            "AUTH_FAILURE",
            "LOW",
            {"username": username, "password": password, "status": "REJECTED"},
            self.client_ip
        )
        return paramiko.AUTH_FAILED

    def get_allowed_auths(self, username):
        return 'password'

    def check_channel_shell_request(self, channel):
        self.event.set()
        return True

    def check_channel_pty_request(self, channel, term, width, height, pixelwidth, pixelheight, modes):
        return True

def handle_connection(client, addr):
    ip = addr[0]
    if ip in _blocklist:
        log_event("ACCESS_BLOCKED", "MEDIUM",
                  {"msg": "connection refused by containment"}, ip)
        try:
            client.close()
        except OSError:
            pass
        return
    print(f" [+] New Connection: {ip}")

    try:
        transport = paramiko.Transport(client)
        transport.add_server_key(paramiko.RSAKey(filename=HOST_KEY_PATH))
        
        server = HoneyServer(ip)
        try:
            transport.start_server(server=server)
        except paramiko.SSHException:
            return

        # Wait for auth
        chan = transport.accept(20)
        if not chan:
            return

        server.event.wait(10)
        if not server.event.is_set():
            return

        # --- INTERACTIVE SHELL SIMULATION ---
        
        chan.send("Welcome to Ubuntu 22.04.2 LTS (GNU/Linux 5.15.0-60-generic x86_64)\r\n")
        chan.send("ASTRA DYNAMICS AUTHORIZED PERSONNEL ONLY\r\n\r\n")
        
        while True:
            chan.send("admin@astra-server:~$ ")
            command = ""
            while not command.endswith("\r"):
                transport = chan.recv(1024)
                chan.send(transport) # Echo back chars
                command += transport.decode("utf-8")
            
            chan.send("\r\n")
            cmd = command.strip()
            
            if cmd == 'exit':
                break
            
            # Log the command
            if cmd:
                print(f" [>] Command executed: {cmd}")
                log_event("COMMAND_EXECUTED", "HIGH", {"command": cmd}, ip)

            # Fake Response
            if cmd in FAKE_FILES:
                chan.send(FAKE_FILES[cmd] + "\r\n")
            elif cmd == "":
                pass
            else:
                chan.send(f"bash: {cmd}: command not found\r\n")

        chan.close()

    except Exception as e:
        print(f" [!] Connection Error: {e}")

# Start Socket Listener
sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
sock.bind(('0.0.0.0', SSH_PORT))
sock.listen(100)

print(f" [ Astra Honeypot ] Listening on port {SSH_PORT}...")

while True:
    try:
        client, addr = sock.accept()
        threading.Thread(target=handle_connection, args=(client, addr)).start()
    except Exception as e:
        print(f" [!] Accept Error: {e}")