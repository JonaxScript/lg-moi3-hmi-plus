#!/bin/sh
# Run the release's existing AA registration, including recovery, first.
set -eu
cluster=${0%/*}
/bin/sh "$cluster/boot-register-map.sh" "$@"
release=${cluster%/cluster}
case "$release" in /vw/hmiplus/releases/*) ;; *) exit 0;; esac
case "${release#/vw/hmiplus/releases/}" in ''|*[!A-Za-z0-9-]*) exit 0;; esac
[ ! -L "$release" ] && [ ! -L "$cluster" ] && [ -f "$cluster/COMPATIBLE" ] || exit 0
[ "$(cat /run/hmiplus/release)" = "$release" ] || exit 0
grep -Fqx "allow $release" /run/hmiplus/boot-health.gate || exit 0
python -B "$cluster/activate.py" --check || { echo 'CARPLAY_SKIPPED unknown firmware'; exit 0; }

# An installer older than this release stages unknown files without execute
# permission. Set the label and mode here so its update still works. Leave
# correct files alone: /vw can be read-only during boot.
for name in carplay-supervisor carplay-sender; do
 [ -f "$cluster/$name" ] && [ ! -L "$cluster/$name" ] || { echo "CARPLAY_SKIPPED missing $name"; exit 0; }
 [ -x "$cluster/$name" ] ||
  { chsmack -a common::bin "$cluster/$name" && chmod 755 "$cluster/$name"; } ||
  { echo "CARPLAY_SKIPPED cannot prepare $name"; exit 0; }
done

# Do not start or restart any phone service. This service also serializes
# source changes while no phone is connected, independent of AA's lifetime.
unit=hmiplus-carplay-cluster.service
mkdir -p /run/systemd/system
tmp=$(mktemp /run/systemd/system/.carplay.XXXXXX)
trap 'rm -f "$tmp"' EXIT
cat >"$tmp" <<EOF
[Unit]
Description=HMI+ cluster map selection and CarPlay
[Service]
Type=simple
RuntimeDirectory=hmiplus-carplay
WorkingDirectory=$cluster
ExecStart=$cluster/carplay-supervisor
ExecStopPost=$cluster/carplay-supervisor --restore
Restart=on-failure
RestartSec=3s
TimeoutStopSec=35s
KillMode=mixed
EOF
chmod 644 "$tmp"
mv "$tmp" "/run/systemd/system/$unit"
systemctl daemon-reload
systemctl start --no-block "$unit"
