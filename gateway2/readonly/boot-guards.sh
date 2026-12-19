# JZ02 hardware preflight for the alternate init. Never call from stock Debian.
check_storage() {
    [ "$("$bb" cat "$sys/class/block/mmcblk0/size")" = 7569408 ] || return 1
    [ "$("$bb" cat "$sys/class/block/mmcblk0/queue/logical_block_size")" = 512 ] || return 1
    "$bb" grep -qx 'PARTNAME=userdata' "$sys/class/block/mmcblk0p27/uevent"
}
protect_partitions() {
    n=1
    while [ "$n" -le 26 ]; do
        node="$dev/mmcblk0p$n"
        "$bb" blockdev --setro "$node" || return 1
        [ "$("$bb" blockdev --getro "$node")" = 1 ] || return 1
        n=$((n + 1))
    done
}
check_temperatures() {
    count=0
    for z in "$sys"/class/thermal/thermal_zone*; do
        [ -r "$z/type" ] && [ -r "$z/temp" ] || return 1
        [ -n "$("$bb" cat "$z/type")" ] || return 1
        temp=$("$bb" cat "$z/temp") || return 1
        case "$temp" in ''|*[!0-9]*) return 1;; esac
        [ "$temp" -gt 0 ] && [ "$temp" -lt 80000 ] || return 1
        count=$((count + 1))
    done
    [ "$count" -ge 6 ]
}
