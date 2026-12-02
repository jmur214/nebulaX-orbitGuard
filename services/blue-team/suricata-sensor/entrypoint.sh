#!/bin/bash
# Run Suricata on the lab network interface and ship its alerts to the core.
# If either process exits, the container exits (and Compose restarts it),
# so a dead sensor is never silently "up".
set -euo pipefail

IFACE="${IFACE:-nebulax-br0}"
LOG_DIR="${LOG_DIR:-/var/log/suricata}"
APP_DIR="${APP_DIR:-/app}"
RULES="${RULES:-$APP_DIR/rules/nebulax.rules}"
export EVE_PATH="$LOG_DIR/eve.json"
# Ignore the lab's management plane (telemetry to the core API, database,
# cache). In a real deployment this traffic rides a separate management
# network; here we exclude it with a BPF filter so the sensor doesn't alert on
# log messages that quote attack strings.
CAPTURE_FILTER="${CAPTURE_FILTER:-not (tcp port 8000 or tcp port 5432 or tcp port 6379)}"

mkdir -p "$LOG_DIR"

# The lab bridge appears once Compose creates the network; wait for it.
for _ in $(seq 1 60); do
    [ -e "/sys/class/net/$IFACE" ] && break
    echo " [ sensor ] waiting for interface $IFACE ..."
    sleep 2
done
[ -e "/sys/class/net/$IFACE" ] || { echo " [!] interface $IFACE never appeared"; exit 1; }

echo " [ sensor ] Suricata $(suricata -V | awk '{print $5}') on $IFACE, rules: $RULES"
suricata -T -S "$RULES" -l "$LOG_DIR" >/dev/null   # fail fast on a bad rule

# --pcap: libpcap capture. Plenty for lab traffic volumes and avoids AF_PACKET
#         ring-size failures on interfaces with large MTUs.
# -k none: don't drop packets with offloaded (unset) checksums, common on
#          Docker bridges and veth pairs.
rm -f "$LOG_DIR/suricata.log"
suricata --pcap="$IFACE" -S "$RULES" -l "$LOG_DIR" -k none "$CAPTURE_FILTER" &
SURICATA_PID=$!

# Suricata can stay alive with a failed capture thread, which would make a
# dead sensor look healthy. Require an explicit "Engine started".
for _ in $(seq 1 60); do
    grep -q "Engine started" "$LOG_DIR/suricata.log" 2>/dev/null && break
    if grep -qE "Error: (threads|af-packet|pcap)" "$LOG_DIR/suricata.log" 2>/dev/null \
       || ! kill -0 $SURICATA_PID 2>/dev/null; then
        echo " [!] Suricata failed to start capturing on $IFACE:"
        grep -E "Error" "$LOG_DIR/suricata.log" || true
        kill $SURICATA_PID 2>/dev/null || true
        exit 1
    fi
    sleep 1
done
grep -q "Engine started" "$LOG_DIR/suricata.log" \
    || { echo " [!] Suricata did not report Engine started"; kill $SURICATA_PID; exit 1; }
echo " [ sensor ] capture running on $IFACE (filter: $CAPTURE_FILTER)"

python -u "$APP_DIR/shipper.py" &
SHIPPER_PID=$!

trap 'kill $SURICATA_PID $SHIPPER_PID 2>/dev/null || true' TERM INT
wait -n $SURICATA_PID $SHIPPER_PID
echo " [!] a sensor process exited; stopping container"
kill $SURICATA_PID $SHIPPER_PID 2>/dev/null || true
exit 1
