#!/bin/bash
# Run as your normal Ubuntu user. Only the named USB NIC needs elevated commands.
set -euo pipefail
cd "$(dirname "$0")"
dev=enx020000000002
uuid=32e50df3-f68f-42f8-b3ae-34dc4848bb7d
file=JZ02-USB-management.nmconnection
dst=/etc/NetworkManager/system-connections/$file
[[ $(< /sys/class/net/$dev/address) == 02:00:00:00:00:02 ]]
[[ $(< /sys/class/net/$dev/device/../serial) == 123456789012 ]]
[[ $(ip -4 route get 1.1.1.1) == *' dev enp7s0 '* ]] || { echo 'Unexpected primary interface. Aborting.'; exit 1; }
nmcli --offline con modify ipv4.never-default yes < "$file" >/dev/null
sudo -v
if sudo test -e "$dst"; then sudo cmp "$file" "$dst"; else sudo install -m600 -o root -g root "$file" "$dst"; fi
sudo nmcli con load "$dst"
sudo ip link set dev "$dev" up
sudo nmcli -w 35 con up uuid "$uuid" ifname "$dev"
ip -4 route get 1.1.1.1
ip -4 route get 192.168.5.1
nmcli -f IP4.GATEWAY,IP4.DNS dev show "$dev"
[[ $(ip -4 route get 1.1.1.1) == *' dev enp7s0 '* ]]
[[ $(ip -4 route get 192.168.5.1) == *" dev $dev "* ]]
[[ -z $(ip -4 route show default dev "$dev") && -z $(ip -6 route show default dev "$dev") ]]
