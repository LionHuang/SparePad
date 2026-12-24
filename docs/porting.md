# Adding a firmware

Everything that depends on the firmware is in one shell script, `sparepad/systems/<name>.sh`. Copy `nuubos.sh` and fill in these commands. `$PORT` is the file name of the menu entry and `$LIB` is `/usr/lib/sparepad`.

| Command | Must do |
|---|---|
| `detect` | succeed only on this firmware |
| `model` | print the model name |
| `lang` | print the language, such as `en` or `zh-tw` |
| `ports` | print the ports folder; the installer refuses to run from anywhere else |
| `terminal` | print the name of the app where commands can be typed |
| `watch` | run for ever and print one line each time the menu entry is opened |
| `active` | succeed while the menu entry is open |
| `quit` | close the menu entry |
| `prepare` | stop anything that keeps scanning for Bluetooth devices |
| `awake` | tell the firmware that somebody is playing; called once a minute |
| `screen-off`, `dim`, `screen-on` | turn the screen off, dim it, and restore it completely |
| `service-install`, `service-remove` | start `service.sh` at boot, and undo that |
| `rescan` | refresh the game list |

It also needs BlueZ 5 with `bluetoothd`, Python 3, SDL2 with SDL2_ttf and SDL2_gfx, and a profile for its input devices ([devices.md](devices.md)). For a non-Latin language, set `SPAREPAD_FONT` if the font is not where `ui.py` looks.

Things that cost us time:

- A Bluetooth page that keeps scanning can leave no air time for advertising. The phone then sees nothing, although BlueZ reports that everything is fine.
- Screen and Bluetooth are separate processes on purpose. On nuubOS a port runs in a sandbox without the system D-Bus.
- Files in the ports folder can be changed by any port, so nothing there is run as root after installation.

To test without a phone, run these on any computer. The second one goes through every screen in every language.

```
python tests/test_local.py
python tests/test_ui.py
```

The screen has two arrangements, one for square and one for wide displays, and picks by itself. To see how it looks at another size, run this on a handheld. It writes BMP files and lists texts that overlap.

```
python3 tests/render_ui.py /tmp/out 640x480
```

## Making the file people install

`python3 build.py` packs the `sparepad` folder into one file, `dist/pad`. It is a shell script with the program packed at the end; run it on the handheld with `sh`.
