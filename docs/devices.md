# Handheld profiles

A profile tells SparePad which key is which. It is a JSON file in `sparepad/devices/` and holds data only, never code. The easy way to make one is **Set up buttons…** in the settings, which writes `my-device.json`. To add one by hand, copy it into that folder, reopen sparepad and choose it under **Handheld profile**. It is kept only if you press A within 15 seconds, so a wrong profile cannot lock you out.

```json
{
  "format": 1,
  "name": "My Handheld",
  "models": ["My Handheld"],
  "layout": "nintendo",
  "inputs": ["gpio-keys-gamepad", "adc-joystick"],
  "buttons": {"a": "0:k305", "b": "0:k304", "select": "0:k314", "start": "0:k315", "up": "0:k544", "l2": "1:a2+"},
  "axes": {"lx": "1:a0", "ly": "1:a1-"}
}
```

| Field | Meaning |
|---|---|
| `name` | shown in the menu |
| `models` | model names this fits; used by **Auto** (printed as `model` in `/tmp/sparepad.log`) |
| `systems` | firmware names this fits, when the model does not matter |
| `inputs` | names of the input devices, as listed in `/proc/bus/input/devices` |
| `buttons` | `a b x y l1 r1 l2 r2 select start l3 r3 up down left right`. A, B, Select and Start are required, leave out what does not exist |
| `axes` | `lx ly rx ry`, where right and down are positive |
| `layout` | where A, B, X and Y are: `nintendo` (B at the bottom, A on the right; the default) or `xbox` (A at the bottom, B on the right) |
| `labels` | optional: what is printed on a button if it differs, such as `{"select": "-", "start": "+"}`, 8 letters at most. The screen uses these names |
| `bt_name` | optional: the name phones see, 18 letters at most. A name typed in the settings wins; without either, the model name is used |
| `sticks_from` | optional: an input device that tells how many sticks are real |

A binding is `k305` for key 305, `a2+` or `a2-` for one side of axis 2 used as a button, `a0` for a stick axis and `a0-` for a reversed one. `1:` in front means the second entry of `inputs`.

Name the buttons as they are printed on the handheld and set `layout`. The phone always gets the position, so the bottom button is A in Android games on every handheld. Buttons that are not in the profile are not drawn.
