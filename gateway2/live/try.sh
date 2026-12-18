#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
case ${1:-} in trial-a|trial-b|trial-ncm|trial-usb|trial-rndis) ;; *) exit 2;; esac
s=(ssh -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=2 root@192.168.5.1)
if ! fastboot devices | grep -q '^1234abcd'; then
 "${s[@]}" 'set -e; grep -aq openstick,jz02-v10 /proc/device-tree/compatible; systemctl is-enabled --quiet jz02-trial.timer; sync; reboot-fastboot' || test $? = 255
fi
for i in {1..35}; do fastboot devices|grep -q '^1234abcd' && break; sleep 1; done
timeout 8 fastboot -s 1234abcd getvar product 2>&1|grep -F 'product: lk2nd-msm8916'
sha256sum -c test/qemu-zImage.sha256
python3 - "$1" <<'PY'
from pathlib import Path
import sys
b=Path('out/'+sys.argv[1]+'.img').read_bytes();z=Path('out/zImage').read_bytes()
assert b[2048:2048+len(z)]==z and b'jz02.trial=1' in b[64:576]
PY
timeout 30 fastboot -s 1234abcd boot out/"$1".img
for i in {1..35}; do
 if "${s[@]}" 'uname -r; cat /proc/uptime' 2>/dev/null; then break; fi
 sleep 1
done
"${s[@]}" 'uname -r; cat /proc/cmdline; systemctl is-active jz02-trial.timer jz02-health; nmcli device status; ls -l /dev/net/tun; ls /sys/bus/platform/drivers/{pm8941-pwrkey,msm-restart}/; ls /sys/class/thermal; cat /sys/devices/system/cpu/cpufreq/policy0/{scaling_driver,scaling_governor,scaling_cur_freq,scaling_available_frequencies,stats/time_in_state}; cat /sys/devices/system/cpu/cpuidle/current_driver; cat /sys/kernel/debug/devices_deferred | head -20; for z in /sys/class/thermal/thermal_zone*; do echo $(cat $z/type) $(cat $z/temp); done; systemctl --failed --no-pager'
