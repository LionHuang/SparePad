#!/bin/sh
# System file for nuubOS. Everything that differs between firmwares lives here.
# Copy it to port another firmware: docs/porting.md explains each command.
# $PORT is the file name of the menu entry, $LIB is /usr/lib/sparepad.
INIT=/etc/init.d/S50sparepad

case "${1:-}" in
    detect) command -v nuubos-portsctl > /dev/null 2>&1 ;;
    model) tr -d '\0' < /proc/device-tree/model | sed 's/^Anbernic *//; s/ *$//' ;;
    lang) nuubos-localizationctl status 2> /dev/null | sed -n 's/^language=//p' ;;

    ports) nuubos-libraryctl status | sed -n 's/^ports_root=//p' ;;
    terminal) case "$(sh "$0" lang)" in zh-tw) echo 終端機 ;; *) echo Terminal ;; esac ;;

    # one line every time the menu entry is opened, for ever
    watch)
        nuubos-portsctl watch 2> /dev/null | while read -r line; do
            [ "$line" = "session_port=$PORT" ] && echo open
        done ;;
    active)
        case "$(nuubos-portsctl status 2> /dev/null)" in
            *"session_port=$PORT"*) exit 0 ;;
        esac
        exit 1 ;;
    quit) nuubos-portsctl quit ;;

    # the Bluetooth page keeps scanning, which leaves no air time for advertising
    prepare) dbus-send --system --print-reply --reply-timeout=3000 --dest=org.nuubOS.Bluetooth \
        / org.nuubOS.Bluetooth1.StopDiscoverySession ;;
    awake) nuubos-systemctl activity ;;
    dim) nuubos-displayctl brightness-live 1 ;;
    screen-off) nuubos-displayctl screen off ;;     # stick lights follow the user's own setting
    screen-on) nuubos-displayctl screen on; nuubos-displayctl restore ;;

    service-install)
        cp "$LIB/service.sh" "$INIT"
        chmod 755 "$INIT"
        "$INIT" start ;;
    service-remove)
        [ -x "$INIT" ] && "$INIT" stop
        rm -f "$INIT" ;;
    rescan) nuubos-libraryctl scan ;;
    *) exit 2 ;;
esac
