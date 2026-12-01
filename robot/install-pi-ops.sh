#!/usr/bin/env bash
# Install the ArmPi host operations guards. Run on the robot as root:
#
#   sudo bash install-pi-ops.sh            # default: 15 s hardware watchdog
#   sudo bash install-pi-ops.sh --no-watchdog
#
# It installs four independent layers, each of which can be removed on its own:
#
# 1. Health timer: `/usr/local/sbin/armpi-ops-health` every 30 s. It restarts a
#    gateway or sshd after three consecutive failed probes and logs memory
#    pressure with the top resident processes.
# 2. Restart policies: `start_node` gets Restart=on-failure so a crash does not
#    need a manual start. `armpi-gateway-pose` gets Restart=no: ArmPi Ultra is
#    Frozen (ADR-0007, 2026-11-28) and its motion gateway must not be
#    resurrected. A supervised session starts it by hand and stops it after.
#    `start_node` also waits for a stable `/dev/rrc`: the CH340 servo adapter
#    can re-enumerate after boot, and the vendor controller exits on ENOENT
#    while the ROS launch stays up (2026-11-27).
# 3. OOM protection: sshd and both gateways get a negative OOMScoreAdjust so
#    the next memory hog is killed instead of the operator's only way in.
# 4. Hardware watchdog: systemd pings the BCM2835 watchdog and the board
#    reboots by itself if user space stops responding (the 2026-11-24 wedge
#    accepted TCP but never completed an SSH banner and needed a power cycle).
#    The Broadcom timer's timeout is fixed at 15 s and cannot be changed, so
#    that is the effective worst-case recovery time.
#
# Nothing here moves the arm: restarts only re-exec gateways and the ROS
# bringup. A watchdog reboot *does* run the vendor boot sequence, which moves
# the arm, so keep the workspace clear when the robot is unattended.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WATCHDOG=1
for arg in "$@"; do
    case "$arg" in
        --no-watchdog) WATCHDOG=0 ;;
        -h|--help) sed -n '2,25p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown argument: $arg" >&2; exit 2 ;;
    esac
done

[[ $EUID -eq 0 ]] || { echo "run as root (sudo bash $0)" >&2; exit 1; }

echo "== health script and units"
install -m 0755 "$HERE/armpi-ops-health" /usr/local/sbin/armpi-ops-health
install -m 0644 "$HERE/armpi-ops-health.service" /etc/systemd/system/armpi-ops-health.service
install -m 0644 "$HERE/armpi-ops-health.timer" /etc/systemd/system/armpi-ops-health.timer

echo "== restart policies and OOM protection"
install -d /etc/systemd/system/armpi-gateway-pose.service.d \
           /etc/systemd/system/armpi-gateway.service.d \
           /etc/systemd/system/start_node.service.d \
           /etc/systemd/system/ssh.service.d
cat > /etc/systemd/system/armpi-gateway-pose.service.d/restart.conf <<'EOF'
# ArmPi Ultra is Frozen (ADR-0007, 2026-11-28). The pose gateway is the motion
# authority; it must not be resurrected after the freeze. A supervised session
# starts it by hand and stops it afterwards.
[Service]
Restart=no
RestartSec=5
OOMScoreAdjust=-500
EOF
cat > /etc/systemd/system/armpi-gateway.service.d/oom.conf <<'EOF'
# Keep the read-only gateway (cameras + telemetry) alive under memory pressure.
[Service]
OOMScoreAdjust=-500
EOF
cat > /etc/systemd/system/start_node.service.d/restart.conf <<'EOF'
# A failed vendor bringup used to stay down until someone SSH'd in.
# Restarting it re-execs the ROS launch; it does not command the arm.
[Service]
Restart=on-failure
RestartSec=15
OOMScoreAdjust=-300
[Unit]
StartLimitIntervalSec=300
StartLimitBurst=5
EOF
cat > /etc/systemd/system/start_node.service.d/rrc-wait.conf <<'EOF'
# 2026-11-27: the CH340 servo adapter re-enumerated ~50 s after boot, exactly
# when ros_robot_controller opened /dev/rrc. The controller exited on ENOENT,
# but the ROS launch stayed up, so Restart=on-failure never fired.
# Wait until the resolved device has been unchanged for 15 s (max 90 s)
# before launching. This only waits; it never opens the port and never
# commands the arm.
[Service]
ExecStartPre=/bin/bash -c 'last=""; stable=0; for i in $(seq 1 90); do cur="$(readlink -f /dev/rrc 2>/dev/null || true)"; if [ -n "$cur" ] && [ "$cur" = "$last" ]; then stable=$((stable+1)); else stable=0; last="$cur"; fi; if [ "$stable" -ge 15 ]; then exit 0; fi; sleep 1; done; echo "WARN: /dev/rrc not stable after 90 s; starting anyway" >&2; exit 0'
EOF
cat > /etc/systemd/system/ssh.service.d/oom.conf <<'EOF'
# sshd is the only remote way in; never let the OOM killer pick it first.
[Service]
OOMScoreAdjust=-800
EOF

echo "== hardware watchdog"
install -d /etc/systemd/system.conf.d
if [[ "$WATCHDOG" == "1" ]]; then
    cat > /etc/systemd/system.conf.d/10-runtime-watchdog.conf <<'EOF'
# Reboot if systemd stops pinging the BCM2835 watchdog. The chip's timeout is
# fixed at 15 s; systemd pings it every 7.5 s. This is the only automatic
# recovery from a user-space wedge (2026-11-24: TCP accepted, no SSH banner,
# gateway socket dead, manual power cycle required).
[Manager]
RuntimeWatchdogSec=15
EOF
else
    rm -f /etc/systemd/system.conf.d/10-runtime-watchdog.conf
fi

systemctl daemon-reload
systemctl enable --now armpi-ops-health.timer >/dev/null
if [[ "$WATCHDOG" == "1" ]]; then
    # Reload PID 1 in place so it opens /dev/watchdog without a reboot.
    systemctl daemon-reexec
fi

echo "== status"
systemctl is-enabled armpi-ops-health.timer
systemctl is-active armpi-ops-health.timer
systemctl show -p RuntimeWatchdogUSec
[[ "$WATCHDOG" == "1" ]] && ls -l /proc/1/fd 2>/dev/null | grep -i watchdog || true
systemctl start armpi-ops-health.service
cat /run/armpi-ops/status.json 2>/dev/null || echo "WARN: no status file yet"
