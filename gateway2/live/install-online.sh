#!/bin/sh
# Run locally on the board, not on the build host. Does not rebind the current UDC.
set -eu
umask 022
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] && grep -aq 'openstick,jz02-v10' /proc/device-tree/compatible || exit 1
[ "$(findmnt -no SOURCE /)" = /dev/mmcblk0p27 ] || exit 1
[ -x /usr/local/sbin/jz02-usb-net ] && [ -x /usr/sbin/dnsmasq ] || exit 1
D=/usr/local/lib/jz02-gw
S=/etc/systemd/system
if [ "${1:-}" = remove ]; then
 test -f "$D/owned"
 while read -r file; do rm -f -- "$file"; done <"$D/owned"
 rm -f /etc/jz02-usb-mode /etc/jz02-next /etc/jz02-share /etc/jz02-usb-rescue "$D/owned"
 rmdir "$D"
 systemctl daemon-reload
 echo 'Reboot for original ECM. USB not rebound.'; exit 0
fi
[ ! -e "$D" ] || { echo 'Already staged; review existing files first.'; exit 1; }
for f in /etc/jz02-usb-mode /etc/jz02-next /etc/jz02-share /etc/jz02-usb-rescue; do test ! -e "$f"; done
[ "${1:-}" = stage ] || { echo 'Use: sh install.sh stage | remove'; exit 2; }
[ ! -e /usr/local/sbin/jz02-lte ] && [ ! -e /usr/local/sbin/jz02-usb ] || exit 1
systemctl is-enabled --quiet jz02-trial.timer || { echo 'Missing trial reboot timer; aborting.' >&2; exit 1; }
# Existing live LTE: never replace the profile or toggle WWAN.
test -s /usr/share/mobile-broadband-provider-info/serviceproviders.xml
sha256sum -c pre.sha256
systemctl is-enabled --quiet lte-up.service
test -n "$(nmcli -g gsm.apn con show id lte)"
[ "$(nmcli -g connection.autoconnect con show id lte)" = yes ]
install -d -m755 "$D"
touch "$D/owned"
own() { test ! -e "$1" && test ! -L "$1" || { echo "Conflict: $1" >&2; exit 1; }; mkdir -p "$(dirname "$1")"; echo "$1" >>"$D/owned"; }
unit() { own "$S/$1"; install -m644 /dev/stdin "$S/$1"; }
for x in usb-net usb-boot usb-lan zram-start panel serial-ssh; do own "$D/$x"; install -m755 "$x" "$D/$x"; done
for x in jz02-usb jz02-lte; do own /usr/local/sbin/$x; install -m755 "$x" /usr/local/sbin/$x; done
unit jz02-usb.service.d/80-gateway.conf <<'EOF'
[Service]
ExecStart=
ExecStart=/usr/local/lib/jz02-gw/usb-boot
EOF
unit jz02-fallback.timer <<'EOF'
[Unit]
Description=Reboot once if new USB mode is not confirmed
[Timer]
OnActiveSec=180s
AccuracySec=1s
Unit=reboot.target
EOF
unit jz02-lan.service <<'EOF'
[Unit]
After=jz02-usb.service NetworkManager.service
ConditionPathExists=/run/jz02-active
StartLimitIntervalSec=300
StartLimitBurst=3
[Service]
ExecStart=/usr/local/lib/jz02-gw/usb-lan
Restart=on-failure
RestartSec=15s
EOF
unit jz02-panel.socket <<'EOF'
[Unit]
DefaultDependencies=no
After=jz02-usb.service
Before=shutdown.target
Conflicts=shutdown.target
ConditionPathExists=/run/jz02-active
[Socket]
ListenStream=192.168.5.1:8080
FreeBind=yes
BindToDevice=usb0
Accept=yes
MaxConnections=4
TriggerLimitIntervalSec=30s
TriggerLimitBurst=40
EOF
unit jz02-panel@.service <<'EOF'
[Service]
DynamicUser=yes
User=jz02-panel
ExecStart=/usr/local/lib/jz02-gw/panel
StandardInput=socket
StandardOutput=socket
RuntimeMaxSec=5
MemoryMax=8M
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
EOF
unit jz02-serial.service <<'EOF'
[Unit]
After=jz02-usb.service ssh.service
ConditionPathExists=/dev/ttyGS0
ConditionPathExists=/run/jz02-active
StartLimitIntervalSec=300
StartLimitBurst=4
[Service]
ExecStart=/usr/local/lib/jz02-gw/serial-ssh
Restart=on-failure
RestartSec=15s
EOF
unit jz02-zram.service <<'EOF'
[Unit]
ConditionKernelVersion=6.12.117-jz02-gw2
ConditionPathExists=/dev/zram0
After=systemd-udev-trigger.service
[Service]
Type=oneshot
ExecStart=/usr/local/lib/jz02-gw/zram-start
RemainAfterExit=yes
EOF
for u in jz02-lan.service jz02-zram.service jz02-panel.socket jz02-serial.service; do
 f="$S/multi-user.target.wants/$u"; own "$f"; ln -s "../$u" "$f"
done
for u in tailscaled hysteria2-client hysteria-client frpc frps dnsmasq hostapd; do
 {
  printf '[Unit]\nStartLimitIntervalSec=300\nStartLimitBurst=3\n'
  if [ "$u" = tailscaled ]; then echo 'ConditionPathExists=/dev/net/tun'; fi
  printf '[Service]\nRestartSec=20s\n'
 } | unit "$u.service.d/80-jz02-limit.conf"
done
systemctl daemon-reload
if [ ! -c /dev/net/tun ] && systemctl cat tailscaled.service >/dev/null 2>&1; then systemctl stop tailscaled.service; fi
sha256sum -c pre.sha256
sync
echo 'Staged. Original kernel uses original ECM. First gateway boot: confirm within 180 seconds.'
