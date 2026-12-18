#!/bin/sh
# Run by install.sh after board checks. Operates offline; never starts a data call.
set -eu
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] && grep -aq 'openstick,jz02-v10' /proc/device-tree/compatible || exit 1
sha256sum -c SHA256SUMS
[ -f /etc/NetworkManager/system-connections/lte.nmconnection ]
[ "$(nmcli -g connection.type connection show id lte)" = gsm ]
active=$(nmcli -t -f TYPE connection show --active)
if printf '%s\n' "$active" | grep -qx gsm; then echo 'Active WWAN, aborting before installation.' >&2; exit 1; fi
nmcli radio wwan off
if ! dpkg-query -W -f='${Status}' mobile-broadband-provider-info 2>/dev/null | grep -qx 'install ok installed'; then
 dpkg -i ./mobile-broadband-provider-info_20250613-2_all.deb
fi
test -s /usr/share/mobile-broadband-provider-info/serviceproviders.xml
sh ../jz02-lte prepare
