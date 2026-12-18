#!/bin/sh
set -eu
cd /root/jz02-dual/web
B=/root/jz02-web-backup.$(date +%s)
mkdir -p "$B"
tar -czf "$B/old.tgz" -C / etc/systemd/system/jz02-panel.socket etc/systemd/system/jz02-panel@.service usr/local/lib/jz02-gw/panel 2>/dev/null || tar -czf "$B/old.tgz" -C / etc/systemd/system/jz02-panel.socket usr/local/lib/jz02-gw/panel
sha256sum panel jz02-panel.socket jz02-panel.service jz02-web-settings.socket jz02-web-settings@.service jz02-txpower.service 86-jz02-txpower 95-jz02-txpower.rules > "$B/new.sha256"
umask 077
mkdir -p /etc/jz02-web; chmod 700 /etc/jz02-web
[ -s /etc/jz02-web/token ] || od -An -tx1 -N16 /dev/urandom | tr -d ' \n\t' > /etc/jz02-web/token
chmod 600 /etc/jz02-web/token
[ -s /etc/jz02-web/cert.pem ] && [ -s /etc/jz02-web/key.pem ] || { openssl ecparam -name prime256v1 -genkey -noout -out /etc/jz02-web/key.pem && openssl req -x509 -new -key /etc/jz02-web/key.pem -nodes -days 3650 -out /etc/jz02-web/cert.pem -subj '/CN=jz02.home.arpa' -addext 'subjectAltName=IP:100.64.66.1,IP:fd64:66::1,DNS:jz02.home.arpa'; } 2>/dev/null
chmod 600 /etc/jz02-web/key.pem; chmod 644 /etc/jz02-web/cert.pem
install -m755 panel /usr/local/lib/jz02-gw/panel
install -m644 jz02-panel.socket jz02-panel.service jz02-web-settings.socket jz02-web-settings@.service jz02-txpower.service /etc/systemd/system/
install -m755 86-jz02-txpower /etc/NetworkManager/dispatcher.d/
install -m644 95-jz02-txpower.rules /etc/udev/rules.d/
udevadm control --reload
systemctl stop jz02-panel.service jz02-panel.socket
systemctl stop 'jz02-panel@*' || :
rm -f /etc/systemd/system/jz02-panel@.service /etc/systemd/system/jz02-web-settings.service
systemctl daemon-reload
systemctl reset-failed 'jz02-panel@*' 'jz02-web-settings@*' jz02-panel.socket jz02-web-settings.socket || :
systemctl enable jz02-web-settings.socket jz02-txpower.service
[ -s /etc/jz02-web/txpower ] || { echo 500 > /etc/jz02-web/txpower; chmod 644 /etc/jz02-web/txpower; }
systemctl start jz02-web-settings.socket jz02-panel.socket
/usr/local/lib/jz02-gw/panel txpower-apply
sleep 2
ss -lnt |grep -E ':8080|:8443'
curl -sS --max-time 6 --output /dev/null -w 'http page %{http_code}\n' http://100.64.66.1:8080/status
curl -sS --max-time 6 -k https://100.64.66.1:8443/api/status
T=$(cat /etc/jz02-web/token)
S=$(iw dev wlan0 info |awk '/ssid/{print $2}')
printf 'bad token -> '
curl -sk --max-time 8 -o /dev/null -w '%{http_code}\n' -H 'Origin: https://100.64.66.1:8443' -H 'Content-Type: application/json' -d "{\"Token\":\"00000000000000000000000000000000\",\"SSID\":\"$S\",\"Password\":\"\"}" https://100.64.66.1:8443/api/wifi
printf 'http post -> '
curl -s --max-time 8 -o /dev/null -w '%{http_code}\n' -H 'Origin: http://100.64.66.1:8080' -H 'Content-Type: application/json' -d "{\"Token\":\"$T\",\"SSID\":\"$S\",\"Password\":\"\"}" http://100.64.66.1:8080/api/wifi
printf 'no-change -> '
curl -sk --max-time 12 -H 'Origin: https://100.64.66.1:8443' -H 'Content-Type: application/json' -d "{\"Token\":\"$T\",\"SSID\":\"$S\",\"Password\":\"\"}" https://100.64.66.1:8443/api/wifi
echo
printf 'short ssid -> '
curl -sk --max-time 8 -o /dev/null -w '%{http_code}\n' -H 'Origin: https://100.64.66.1:8443' -H 'Content-Type: application/json' -d "{\"Token\":\"$T\",\"SSID\":\"\",\"Password\":\"\"}" https://100.64.66.1:8443/api/wifi
printf 'short pass -> '
curl -sk --max-time 8 -o /dev/null -w '%{http_code}\n' -H 'Origin: https://100.64.66.1:8443' -H 'Content-Type: application/json' -d "{\"Token\":\"$T\",\"SSID\":\"$S\",\"Password\":\"1234567\"}" https://100.64.66.1:8443/api/wifi
printf 'no-change -> '
curl -sk --max-time 30 -H 'Origin: https://100.64.66.1:8443' -H 'Content-Type: application/json' -d "{\"Token\":\"$T\",\"SSID\":\"$S\",\"Password\":\"\"}" https://100.64.66.1:8443/api/wifi
echo
test -d /sys/class/net/br0/brif/wlan0
iw dev wlan0 info |grep -E 'type AP|ssid|txpower'
curl -sk --max-time 5 https://100.64.66.1:8080/api/history | head -4
systemctl --failed --no-pager
systemctl is-active jz02-panel jz02-web-settings.socket jz02-lan jz02-ra
cat /sys/class/thermal/thermal_zone*/temp
ls -l "$B"; echo BACKUP=$B
