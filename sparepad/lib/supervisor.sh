#!/bin/sh
# Waits for the menu entry to be opened, then runs the gamepad until it is closed.
LIB=/usr/lib/sparepad
. "$LIB/config"
export LIB PORT DIR SYSTEM

# logs/log.txt is the newest, log-9.txt the oldest: one file each time the menu entry is opened.
new_log() {
    LOG=$DIR/logs/log.txt
    mkdir -p "$DIR/logs" 2> /dev/null
    if [ -s "$LOG" ]; then
        for n in 8 7 6 5 4 3 2 1; do
            [ -f "$DIR/logs/log-$n.txt" ] && mv -f "$DIR/logs/log-$n.txt" "$DIR/logs/log-$((n + 1)).txt"
        done
        mv -f "$LOG" "$DIR/logs/log-1.txt"
    fi 2> /dev/null
    ( : > "$LOG" ) 2> /dev/null || LOG=/tmp/sparepad.log        # card full or read-only
}

sys() { sh "$LIB/systems/$SYSTEM.sh" "$@" > /dev/null 2>&1; }

while :; do
    sh "$LIB/systems/$SYSTEM.sh" watch | while read -r _; do
        sys active || continue
        new_log
        while sys active; do
            [ "$(wc -c < "$LOG")" -gt 500000 ] && LOG=/dev/null
            python3 -B "$LIB/sparepad.py" >> "$LOG" 2>&1
            rc=$?
            [ "$rc" = 0 ] && break
            sys screen-on
            sleep 2     # Bluetooth was reset (after sleep, for example): start over
        done
    done
    sleep 3
done
