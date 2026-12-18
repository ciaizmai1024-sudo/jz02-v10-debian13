#!/jz02-ro/busybox sh
# Installed at /jz02-ro/init only in the opt-in RAM image. /init is untouched.
bb=/jz02-ro/busybox
store=/jz-data/.jz02-ro
. /jz02-ro/boot-select.sh
say() { echo "jz02-ro: $*" >&2; }
cleanup() {
    for m in /jz-root/root/.ssh /jz-root/var/lib/tailscale /jz-root/etc/ssh /jz-root/etc/jz02-web \
        /jz-root/etc/NetworkManager/system-connections /jz-root/jz02-ota /jz-root /jz-lower /jz-ram; do
        "$bb" umount "$m" 2>/dev/null || :
    done
}
fallback() {
    say "falling back to stock Debian: $*"
    cleanup
    for m in /jz-data /dev /sys /proc; do "$bb" umount "$m" 2>/dev/null || :; done
    exec /init
}
"$bb" mount -t proc proc /proc || fallback proc
"$bb" mount -t sysfs sysfs /sys || fallback sysfs
"$bb" mount -t devtmpfs devtmpfs /dev || fallback devtmpfs
"$bb" grep -aq 'openstick,jz02-v10' /proc/device-tree/compatible || fallback board
for arg in $("$bb" cat /proc/cmdline); do [ "$arg" != jz02.ro=off ] || fallback manual; done
i=0
until [ -b /dev/mmcblk0p27 ]; do
    [ "$i" -lt 20 ] || fallback userdata-timeout
    i=$((i + 1)); "$bb" sleep 1
done
"$bb" grep -qx 'PARTNAME=userdata' /sys/class/block/mmcblk0p27/uevent || fallback partition
"$bb" mkdir -p /jz-data /jz-root /jz-lower /jz-ram || fallback dirs
"$bb" mount -t ext4 -o rw,noatime,nodev,nosuid,noexec /dev/mmcblk0p27 /jz-data || fallback state
[ -d "$store" ] && [ ! -L "$store" ] && [ ! -L "$store/state" ] && read_state || fallback invalid-state
select_boot
mount_root() {
    slot=$1
    [ -f "$store/$slot.sqfs" ] && [ ! -L "$store/$slot.sqfs" ] || return 1
    set -- $("$bb" sha256sum "$store/$slot.sqfs")
    [ "$1" = "$slot" ] || return 1
    "$bb" mount -t squashfs -o ro,loop,nodev "$store/$slot.sqfs" /jz-lower || return 1
    "$bb" mount -t tmpfs -o size=48m,mode=0700 tmpfs /jz-ram || return 1
    "$bb" mkdir /jz-ram/upper /jz-ram/work || return 1
    "$bb" mount -t overlay overlay -o lowerdir=/jz-lower,upperdir=/jz-ram/upper,workdir=/jz-ram/work /jz-root || return 1
    [ -x /jz-root/sbin/init ] && [ -x /jz-root/usr/local/sbin/jz02-ota ] || return 1
    for p in jz02-ota etc/NetworkManager/system-connections etc/jz02-web etc/ssh var/lib/tailscale root/.ssh; do
        # Refuse unexpected symlinks (including parents) from the offline root image.
        [ "$("$bb" realpath "/jz-root/$p")" = "/jz-root/$p" ] || return 1
        [ -d "/jz-root/$p" ] || return 1
        from="$store"
        if [ "$p" != jz02-ota ]; then
            from="$store/config/$p"
            [ "$("$bb" realpath "$from")" = "$from" ] && [ -d "$from" ] || return 1
        fi
        "$bb" mount -o bind "$from" "/jz-root/$p" || return 1
    done
    [ ! -e /jz-root/etc/jz02-ro-running ] && [ ! -L /jz-root/etc/jz02-ro-running ] || return 1
    (umask 077; printf '%s\n' "$slot" > /jz-root/etc/jz02-ro-running) || return 1
}
if ! mount_root "$selected"; then
    say "cannot mount candidate $selected"
    cleanup
    [ "$selected" != "$active" ] && mount_root "$active" || fallback image
fi
# Transfer API mounts to systemd; reverse any partial transfer on failure.
moved=''
for m in /proc /sys /dev; do
    if [ "$("$bb" realpath "/jz-root$m")" != "/jz-root$m" ] || \
       ! "$bb" mount -o move "$m" "/jz-root$m"; then
        for x in $moved; do "$bb" mount -o move "/jz-root$x" "$x" || :; done
        fallback "move $m"
    fi
    moved="$m $moved"
done
exec "$bb" switch_root -c /dev/console /jz-root /sbin/init
