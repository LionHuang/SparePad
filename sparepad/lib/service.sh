#!/bin/sh
# SparePad: Bluetooth gamepad service. Remove it with: sh <ports>/sparepad/install.sh uninstall
PIDFILE=/run/sparepad.pid

case "${1:-}" in
    start)
        [ -r "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2> /dev/null && exit 0
        setsid sh -c 'echo $$ > /run/sparepad.pid; exec sh /usr/lib/sparepad/supervisor.sh' \
            < /dev/null > /dev/null 2>&1 &
        ;;
    stop)
        [ -r "$PIDFILE" ] && kill -TERM -- "-$(cat "$PIDFILE")" 2> /dev/null
        rm -f "$PIDFILE"
        ;;
    restart) "$0" stop; sleep 1; "$0" start ;;
    *) echo "Usage: $0 {start|stop|restart}" >&2; exit 1 ;;
esac
exit 0
