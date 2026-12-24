#!/usr/bin/env python3
"""Packs the sparepad folder into one file, dist/pad, that installs itself: sh /roms/pad"""
import gzip
import io
import os
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
KEEP = {'': ('.py', '.sh', 'VERSION'), 'lib': ('.py', '.sh'), 'systems': ('.sh',), 'lang': ('.json',), 'devices': ('.json',)}

HEAD = r'''#!/bin/sh
# SparePad: turns this handheld into a Bluetooth gamepad for a phone.
#   sh /roms/pad              install or update
#   sh /roms/pad uninstall    remove
#   sh /roms/pad status       details for a bug report
# The program itself is packed below the last line of this script (tar.gz).
die() { rm -rf "${T:-/nonexistent}"; echo "$*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "Please run as root. / 請用 root 執行。"
T=$(mktemp -d /tmp/sparepad.XXXXXX) || die "No space in /tmp. / 暫存空間不足。"
tail -n +@LINES@ "$0" | gzip -dc > "$T/pad.tar" 2> /dev/null && tar -C "$T" -xf "$T/pad.tar" 2> /dev/null \
    || die "This file is damaged. Please copy it again. / 檔案不完整，請重新複製一次。"
ROOT=
for f in "$T"/sparepad/systems/*.sh; do
    sh "$f" detect && ROOT=$(sh "$f" ports) && break
done
[ -d "$ROOT" ] || die "This system is not supported yet. / 還不支援這個系統。"
ROOT=$(cd "$ROOT" && pwd -P)
case "${1:-install}" in
    install) cp -r "$T/sparepad" "$ROOT/" || die "Copy failed. / 複製失敗。" ;;
    *) [ -f "$ROOT/sparepad/install.sh" ] || die "SparePad is not installed. / 還沒安裝。" ;;
esac
rm -rf "$T"
SPAREPAD_CMD="sh $0" sh "$ROOT/sparepad/install.sh" "$@"
exit $?
'''


def main():
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode='w', format=tarfile.USTAR_FORMAT) as tar:
        for sub, ends in KEEP.items():
            folder = os.path.join(HERE, 'sparepad', sub)
            for name in sorted(os.listdir(folder)):
                path = os.path.join(folder, name)
                if not os.path.isfile(path) or not name.endswith(ends) or name.startswith('my-'):
                    continue
                with open(path, 'rb') as f:
                    data = f.read()
                assert b'\r' not in data, path
                info = tarfile.TarInfo('/'.join(x for x in ('sparepad', sub, name) if x))
                info.size, info.mode = len(data), 0o644
                tar.addfile(info, io.BytesIO(data))
    head = HEAD.replace('@LINES@', str(HEAD.count('\n') + 1)).encode()
    os.makedirs(os.path.join(HERE, 'dist'), exist_ok=True)
    with open(os.path.join(HERE, 'dist', 'pad'), 'wb') as f:
        f.write(head + gzip.compress(raw.getvalue(), 9, mtime=0))
    print('dist/pad', f'{os.path.getsize(os.path.join(HERE, "dist", "pad"))} bytes')


main()
