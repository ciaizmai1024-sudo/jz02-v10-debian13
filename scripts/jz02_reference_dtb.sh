#!/usr/bin/env bash
# Build an OFFLINE candidate DTB. This script does not access a device or factory backup.
set -euo pipefail
[[ $# == 1 ]] || { echo "usage: $0 new-output-dir" >&2; exit 2; }
out=$(realpath -m -- "$1")
cd -- "$(dirname -- "$0")/.."
src=dtbs/msm8916-jz01-45-v33.dtb
test "$(sha256sum "$src" | cut -d' ' -f1)" = 9ca7406570ca2058e2dd1e1bf77d81910fafebaa5a77a9e055396e63471bacb2
for tool in fdtput fdtget dtc; do command -v "$tool" >/dev/null; done
mkdir -- "$out"
dest="$out/msm8916-jz02-v10.OFFLINE.dtb"
cp -- "$src" "$dest"
reset=/gpio-keys/button-restart
mpss=/soc@0/remoteproc@4080000
pinctrl=/soc@0/pinctrl@1000000
[[ "$(fdtget -t x "$dest" "$reset" gpios)" == "49 25 0" ]]
[[ "$(fdtget -t x "$dest" "$mpss" pinctrl-0)" == "61" ]]
[[ "$(fdtget -t x "$dest" "$pinctrl/sim-ctrl-default-state" phandle)" == "61" ]]
fdtput -t s "$dest" / model 'JZ02-V10 offline candidate (unverified)'
fdtput -t s "$dest" / compatible openstick,jz02-v10 thwc,ufi001c qcom,msm8916
# Factory GPIO37, active-high, is F1 in BOTH original Android DTBs.
# Do not turn it into a new forced reboot or LK2nd mode key.
fdtput -t x "$dest" "$reset" linux,code 3b
fdtput -t u "$dest" "$reset" debounce-interval 15
# The JZ01 SIM route pins are not confirmed on V10. Do not apply that default.
# Keep the modem node, clocks, supplies and memory reservations.
fdtput -d "$dest" "$mpss" pinctrl-0
fdtput -d "$dest" "$mpss" pinctrl-names
fdtput -r "$dest" "$pinctrl/sim-ctrl-default-state"
[[ "$(fdtget -t x "$dest" "$reset" gpios)" == "49 25 0" ]]
[[ "$(fdtget -t x "$dest" "$reset" linux,code)" == "3b" ]]
[[ "$(fdtget -t x "$dest" /soc@0/mmc@7824900 bus-width)" == "8" ]]
[[ "$(fdtget -t s "$dest" "$mpss" status)" == "okay" ]]
if fdtget "$dest" "$mpss" pinctrl-0 >/dev/null 2>&1; then exit 1; fi
dtc -q -I dtb -O dts -o "$out/msm8916-jz02-v10.OFFLINE.dts" "$dest"
(cd "$out"; sha256sum -- msm8916-jz02-v10.OFFLINE.{dtb,dts} > SHA256SUMS)
echo 'Offline candidate built. Hardware compatibility and SIM routing unverified.'
