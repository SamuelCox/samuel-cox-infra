#!/usr/bin/env bash
# Only run inside an empty network namespace.
set -euo pipefail
[[ "$(ip -o link show | cut -d " " -f2)" == lo: ]] || exit 1
ip link add eth0 type dummy
ip link set eth0 up
unit=edge/public-egress.service
start=$(sed -n 's/^ExecStart=//p' "$unit")
stop=$(sed -n 's/^ExecStop=//p' "$unit")
read -ra apply <<< "$start"
read -ra remove <<< "$stop"
"${apply[@]}"
"${apply[@]}"
tc qdisc show dev eth0 | grep -F 'qdisc tbf 7: root' | grep -F 'rate 2500Kbit'
"${remove[@]}"
