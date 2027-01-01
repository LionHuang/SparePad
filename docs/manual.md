# SparePad manual

[繁體中文](manual.zh-TW.md) · [Back to the start page](../README.md)

## Copying files to the handheld

`pad` goes into the `roms` folder of the **internal storage**, not of the second SD card. The easiest way is over the network:

1. On the handheld, turn on File Sharing (SMB) in Settings → Connectivity → SERVICES. The password is on the same page.
2. On a Windows PC, open `\\<console address>\nuubOS` in File Explorer. The user name is `root`.
3. Put `pad` into `roms`.

Other ways are in the [nuubOS wiki](https://github.com/nuubos/nuubOS/wiki/Remote-Access).

## Buttons

Hold Select first, then the other button:

| Hold | For | Does |
|---|---|---|
| Select + L1 | 1 second | swap d-pad and left stick |
| Select + R1 | 1 second | settings |
| Select + Start | 2 seconds | exit |

Short presses go to the game as usual.

## Settings

| Item | |
|---|---|
| Swap d-pad and left stick | same as Select + L1 |
| Swap A and B, Swap X and Y | for games where they feel the wrong way round |
| Screen while playing | off, dim, or on |
| Bluetooth name | what phones see, 18 letters at most. Unless you change it, it comes from the profile or the model |
| Handheld profile | leave it on Auto unless the buttons are wrong |
| Set up buttons | press every button once to make a profile for this handheld |
| Use another phone | disconnects this phone and keeps it away for a minute |

## Update and remove

**Update:** replace `pad` with the new one and type `sh /roms/pad` in Terminal again. Your settings and your own profile are kept.

**Remove:** type `sh /roms/pad uninstall`, then delete `roms/pad` and `roms/ports/sparepad`.

## Questions

**The screen went black after connecting.**
It turns off after 30 seconds to save power, and the buttons keep working. Hold Select + R1 to open the settings, which also turns the screen on. To keep it on, change "Screen while playing".

**The phone cannot find the handheld.**
The handheld must show "Waiting for a phone". Leave the handheld's own Bluetooth settings page if it is open: while it searches, phones cannot see the handheld.

**It was paired before and does not connect any more.**
Forget it on the phone and pair again.

**I changed the name, but the phone shows the old one.**
Phones remember the old name. Forget it and pair again.

**The buttons are in the wrong place.**
Buttons are sent by position, as on an Xbox controller: the one at the bottom is A for the phone. To play by the letters printed on the handheld, turn on Swap A and B and Swap X and Y.

**It disconnected while playing.**
The power button puts the handheld to sleep, and that drops the connection. After waking up it waits for the phone again.

**It says the background service is not running.**
A system update removes it. Run the command on the screen to install it again.

**What about the Menu and volume buttons?**
They still control the handheld and are not sent to the phone.

## Reporting a problem

1. Type `sh /roms/pad status` in Terminal. It saves the system details to a file.
2. On a computer, open `roms/ports/sparepad/logs` on the handheld, then open an issue on [GitHub Issues](https://github.com/LionHuang/SparePad/issues) and attach the files in it.
3. Tell us your handheld, your phone, and roughly when it went wrong.

SparePad keeps the logs of the last 10 times you opened it, and `log.txt` is the newest, so it is fine if you have restarted it. They contain connection times, settings and battery level, but no phone names, Bluetooth addresses or which buttons you pressed.

If you made a profile that works well, please share `devices/my-device.json`. The format is in [devices.md](devices.md).

## What it installs

Only new files: `ports/sparepad/`, `/usr/lib/sparepad/`, `/etc/init.d/S50sparepad` and one menu entry in `ports`. The Bluetooth part runs as root, because BlueZ and the firmware tools need it. It opens no network ports and sends nothing to the internet. Logs stay on the handheld, in `ports/sparepad/logs`.
