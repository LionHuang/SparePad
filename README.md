# SparePad: turn your handheld into a wireless controller for your phone

[繁體中文](README.zh-TW.md)

Use the Linux handheld you already own as a controller for Android games on your phone. Nothing to install on the phone.

<img src="docs/img/screens-en.png" width="480" alt="Four screens on the handheld: waiting for a phone, connected, settings, Bluetooth name">

## Three steps

1. **Copy**: download [`pad`](https://github.com/LionHuang/SparePad/releases/latest/download/pad) and put it into the `roms` folder of the handheld ([how to copy files to it](docs/manual.md#copying-files-to-the-handheld)).
2. **Install**: open **Terminal** in Applications on the handheld, type this line and press `↵`:
   ```
   sh /roms/pad
   ```
   The `/` is behind the `123` key at the bottom left. When it says "Installed", you are done.
3. **Pair**: open **SparePad Bluetooth Gamepad** in Ports, choose the name on its screen in the phone's Bluetooth settings, then press **A** on the handheld to accept.

From then on, just open SparePad and the phone reconnects by itself. Hold Select + Start for two seconds to leave. After the handheld's system is updated, repeat step 2.

## Does it work on mine?

| Handheld | System | Status |
|---|---|---|
| Anbernic RG CubeXX | nuubOS 1.0.0 | Works (with a Pixel 9 Pro Fold) |
| Others with Bluetooth | nuubOS | Untested, reports are welcome |
| Any | muOS, Knulli, ROCKNIX and others | Not yet |

- If the buttons do not match, choose "Set up buttons" in the settings and press each button once.
- iPhone, iPad and computers are untested. Rumble is not supported.

## More

- [Manual](docs/manual.md): swapping d-pad and stick, all settings, questions and answers, update and remove
- [Make a profile for your handheld](docs/devices.md)
- [Bring it to another system](docs/porting.md)

## License and name

Copyright (C) 2026 LionHuang. The code is under [GPL-3.0-or-later](LICENSE): you may use, change and share it. If you distribute it, include the source under the same license.

The license covers the code, not the name "SparePad". Unmodified copies may keep the name. If you distribute a modified version, give it another name and do not present it as an official release. You may say that it is based on SparePad.

Not affiliated with nuubOS or Anbernic.
