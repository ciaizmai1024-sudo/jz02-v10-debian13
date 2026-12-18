#!/bin/bash
# Host-side commands only. No flash/erase commands are provided here.
set -euo pipefail
cd "$(dirname "$0")"
serial=1234abcd
remote=(ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=5 root@192.168.5.1)
case ${1:-verify} in
 verify) sha256sum -c SHA256SUMS;;
 stage)
  [[ ${2:-} == sim-removed ]] || { echo 'Power off, remove bound SIM and verify the USB SSH host key first. Then: ./update.sh stage sim-removed'; exit 2; }
  sha256sum -c SHA256SUMS --quiet
  "${remote[@]}" 'set -eu; grep -aq openstick,jz02-v10 /proc/device-tree/compatible; test "$(findmnt -no SOURCE /)" = /dev/mmcblk0p27; test ! -e /root/jz02-gw2; test ! -e /usr/local/lib/jz02-gw; systemctl is-enabled jz02-trial.timer; systemctl cat jz02-trial.timer | grep -F jz02.trial=1; df -h /; uname -r'
  tar cf - install.sh usb-boot usb-net usb-lan jz02-usb jz02-lte serial-ssh panel zram-start check-board lte/{SHA256SUMS,prepare.sh,*.deb} | "${remote[@]}" 'set -eu; mkdir -m700 /root/jz02-gw2; cd /root/jz02-gw2; tar xf -; sh install.sh stage'
  ;;
 trial-a|trial-b|trial-ncm|trial-usb)
  sha256sum -c SHA256SUMS --quiet
  fastboot devices | awk -v s="$serial" '$1==s {found=1} END {exit !found}' || { echo 'Enter lk2nd manually with reboot-fastboot first.'; exit 1; }
  timeout 10 fastboot -s "$serial" getvar product 2>&1 | grep -F 'product: lk2nd-msm8916'
  timeout 40 fastboot -s "$serial" boot "out/$1.img";;
 check) "${remote[@]}" 'sh /root/jz02-gw2/check-board';;
 *) echo 'Usage: ./update.sh verify | stage sim-removed | trial-a | trial-b | trial-ncm | trial-usb | check'; exit 2;;
esac
