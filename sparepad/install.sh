#!/bin/sh
# SparePad, a Bluetooth gamepad for handhelds: install, uninstall or status. Run it ON THE HANDHELD:
#   sh /roms/ports/sparepad/install.sh [install|uninstall|status]
# It only adds files (listed in "remove" below) and changes nothing that is already there.
HERE=$(cd "$(dirname "$0")" && pwd -P) || exit 1
PORTS=$(dirname "$HERE")
LIB=/usr/lib/sparepad
export LIB
die() { echo "$*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "Please run as root. / 請用 root 執行。"
SYSTEM=
for f in "$HERE"/systems/*.sh; do
    s=$(basename "$f" .sh)
    sh "$f" detect && SYSTEM=$s && break
done
[ -n "$SYSTEM" ] || die "This system is not supported yet, see docs/porting.md. / 還不支援這個系統。"
sys() { sh "$HERE/systems/$SYSTEM.sh" "$@"; }

ROOT=$(sys ports)
[ -n "$ROOT" ] && ROOT=$(cd "$ROOT" 2> /dev/null && pwd -P)
# the line to type again after a system update: "sh /roms/pad" when it came from there
CMD=${SPAREPAD_CMD:-sh $HERE/install.sh}
case "$CMD" in *[!A-Za-z0-9/._\ -]*) CMD="sh $HERE/install.sh" ;; esac
case "$HERE" in *[!A-Za-z0-9/._-]*) die "The path has unusual characters: $HERE / 路徑裡有特殊字元。" ;; esac
[ "$HERE" = "${ROOT:-$PORTS}/sparepad" ] \
    || die "Please move this folder to ${ROOT:-ports}/sparepad (it is in $HERE). / 請把資料夾移到 ${ROOT:-ports}/sparepad。"

ENTRY_ZH="SparePad 藍牙搖桿.sh"
ENTRY_EN="SparePad Bluetooth Gamepad.sh"
case "$(sys lang)" in zh*) ENTRY=$ENTRY_ZH ;; *) ENTRY=$ENTRY_EN ;; esac

ours() { [ -f "$1" ] && grep -q "sparepad/ui.py" "$1"; }

# ${X:?} stops the script instead of deleting something else if X is ever empty
remove() {
    [ -d "$LIB" ] && sys service-remove > /dev/null 2>&1
    for e in "$ENTRY_ZH" "$ENTRY_EN"; do
        ours "$PORTS/$e" && rm -f "${PORTS:?}/${e:?}"
    done
    for f in sparepad.py minidbus.py padmap.py supervisor.sh service.sh VERSION config "systems/$SYSTEM.sh"; do
        rm -f "/usr/lib/sparepad/${f:?}"
    done
    rmdir /usr/lib/sparepad/systems /usr/lib/sparepad 2> /dev/null
    rm -f "${HERE:?}/status.json" "${HERE:?}/status.json.new"
}

case "${1:-install}" in
    install)
        command -v python3 > /dev/null || die "python3 is missing. / 缺少 python3。"
        ls /sys/class/bluetooth 2> /dev/null | grep -q hci \
            || die "No Bluetooth adapter found (is it switched on?). / 找不到藍牙，請先開啟藍牙。"
        [ -e "$PORTS/$ENTRY" ] && ! ours "$PORTS/$ENTRY" \
            && die "$PORTS/$ENTRY already exists and is not ours. / 已有同名項目。"
        remove
        mkdir -p "$LIB/systems" && cp "$HERE"/lib/*.py "$HERE"/lib/*.sh "$HERE/VERSION" "$LIB/" \
            && cp "$HERE/systems/$SYSTEM.sh" "$LIB/systems/" || die "Copy failed. / 複製失敗。"
        printf 'SYSTEM="%s"\nPORT="%s"\nDIR="%s"\n' "$SYSTEM" "$ENTRY" "$HERE" > "$LIB/config"
        chown -R root:root "$LIB"
        chmod -R u=rwX,go=rX "$LIB"
        code=$(sys lang | tr -cd 'A-Za-z0-9_-')
        {
            echo '#!/bin/sh'
            echo '# menu entry of sparepad/ui.py'
            echo "export SPAREPAD_LANG='${code:-en}' SPAREPAD_TERMINAL='$(sys terminal | tr -d "'")' SPAREPAD_INSTALL='$CMD'"
            echo 'cd "$(dirname "$0")/sparepad" && exec python3 -B ui.py'
        } > "$PORTS/$ENTRY"
        chmod 755 "$PORTS/$ENTRY" 2> /dev/null
        sys service-install > /dev/null || die "Could not start the service. / 無法啟動背景程式。"
        sync
        sys rescan > /dev/null 2>&1
        echo "Installed. Open \"${ENTRY%.sh}\" in Ports."
        echo "安裝完成，請到 Ports 打開「${ENTRY%.sh}」。" ;;
    uninstall)
        remove
        sync
        sys rescan > /dev/null 2>&1
        echo "Removed. You can now delete the folder $HERE"
        echo "已移除，現在可以刪掉資料夾 $HERE" ;;
    status)     # everything a bug report needs, without names or Bluetooth addresses
        mkdir -p "$HERE/logs" 2> /dev/null
        {
        echo "SparePad $(cat "$HERE/VERSION"), installed: $(cat "$LIB/VERSION" 2> /dev/null || echo no)"
        echo "system: $SYSTEM, $(sed -n 's/^PRETTY_NAME=//p' /etc/os-release), model: $(sys model), language: $(sys lang)"
        echo "python: $(python3 --version 2>&1), bluez: $(bluetoothctl --version 2> /dev/null)"
        echo "input devices:"
        sed -n '/(AVRCP)/d;s/^N: Name=/  /p' /proc/bus/input/devices      # not the names of headphones
        echo "profiles: $(ls "$HERE/devices" | tr '\n' ' ')"
        tail -n 15 "$HERE/logs/log.txt" 2> /dev/null
        } | tee "$HERE/logs/status.txt"
        echo "For a bug report, attach the files in $HERE/logs"
        echo "回報問題時，請附上這個資料夾裡的檔案：$HERE/logs" ;;
    *) sed -n '2,4p' "$0"; exit 2 ;;
esac
