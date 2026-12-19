# Shared by the experimental BusyBox boot hook and offline tests.
valid_digest() {
    [ ${#1} -eq 64 ] || return 1
    case "$1" in *[!0-9a-f]*) return 1;; esac
}
read_state() {
    IFS=' ' read -r active pending attempted extra < "$store/state" || return 1
    [ -z "$extra" ] && valid_digest "$active" || return 1
    [ "$pending" = - ] || valid_digest "$pending" || return 1
    [ "$attempted" = 0 ] || { [ "$attempted" = 1 ] && [ "$pending" != - ]; }
}
select_boot() {
    selected=$active
    if [ "$pending" != - ] && [ "$attempted" = 0 ] && [ -f "$store/$pending.sqfs" ]; then
        # Record the attempt before switching root. Failure to persist means stay on active.
        tmp=$("$bb" mktemp "$store/.attempt.XXXXXX") || return 0
        if printf '%s %s 1\n' "$active" "$pending" > "$tmp" &&
           "$bb" sync && "$bb" mv -f "$tmp" "$store/state" && "$bb" sync; then
            selected=$pending
        fi
        "$bb" rm -f "$tmp"
    fi
}
