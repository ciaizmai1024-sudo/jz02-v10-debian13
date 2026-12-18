#!/bin/bash
set -euo pipefail
sudo -S -p '' -v <~/sudo.txt
file=/run/NetworkManager/system-connections/jz02-wifi-check.nmconnection
[[ ! -e $file && $(nmcli -g GENERAL.STATE dev show wlp8s0|cut -d' ' -f1) == 30 ]]
trap 'sudo -n nmcli -w 6 con delete id jz02-wifi-check >/dev/null 2>&1 || :; sudo -n rm -f "$file"' EXIT
ssh -o HostKeyAlias=192.168.5.1 -o StrictHostKeyChecking=yes -o BatchMode=yes root@100.64.66.1 'set -e; f=/etc/NetworkManager/system-connections/hotspot.nmconnection; printf "[connection]\nid=jz02-wifi-check\nuuid=973c7788-ab71-4c20-83b5-7dc38cc81989\ntype=wifi\ninterface-name=wlp8s0\nautoconnect=false\n[wifi]\nmode=infrastructure\nbssid=02:00:00:00:00:AA\n"; grep -E "^ssid=" "$f"; printf "[wifi-security]\nkey-mgmt=wpa-psk\npmf=1\n"; grep -E "^psk=" "$f"; printf "[ipv4]\nmethod=auto\nnever-default=true\nignore-auto-dns=true\nignore-auto-routes=true\nroute-metric=1500\n[ipv6]\nmethod=auto\nnever-default=true\nignore-auto-dns=true\nroute-metric=1500\n"' |sudo -n sh -c 'umask 077; cat >/run/NetworkManager/system-connections/jz02-wifi-check.nmconnection'
sudo -n nmcli con load "$file"
sudo -n timeout 18 tcpdump -eln -i wlp8s0 'icmp6 and (ip6[40] = 134 or ip6[40] = 133 or ip6[40] = 135 or ip6[40] = 136)' >wifi-ra.log 2>&1 &
sudo -n nmcli -w 22 con up id jz02-wifi-check ifname wlp8s0
sleep 3
ping -6 -I wlp8s0 -c2 -W1 fe80::1111:2222:3333:4444 || :
for i in {1..10}; do ip -6 addr show dev wlp8s0|grep 'fd64:66:' |grep -qv tentative && break; sleep 1; done
ip -br addr show wlp8s0
ip -4 route get 1.1.1.1
ip -6 route show default
ip route get 100.64.66.1
nmcli -f GENERAL.STATE,IP4.ADDRESS,IP4.GATEWAY,IP6.ADDRESS,IP6.GATEWAY device show wlp8s0
ping -6 -I wlp8s0 -c 2 -W 1 fd64:66::1 || :
tail -5 wifi-ra.log
