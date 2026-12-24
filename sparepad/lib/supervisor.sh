#!/bin/sh
# Waits for the menu entry to be opened, then runs the gamepad until it is closed.
LIB=/usr/lib/sparepad
. "$LIB/config"
export LIB PORT DIR SYSTEM
sys() { sh "$LIB/systems/$SYSTEM.sh" "$@" > /dev/null 2>&1; }

while :; do
    sh "$LIB/systems/$SYSTEM.sh" watch | while read -r _; do
        sys active || continue
        : > /tmp/sparepad.log
        while sys active; do
            python3 -B "$LIB/sparepad.py" >> /tmp/sparepad.log 2>&1
            rc=$?
            [ "$rc" = 0 ] && break
            sys screen-on
            sleep 2     # Bluetooth was reset (after sleep, for example): start over
        done
    done
    sleep 3
done
