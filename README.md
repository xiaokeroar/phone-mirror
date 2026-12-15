# Phone Mirror — Android device control bar for the Linux desktop

**English** | [简体中文](README.zh-CN.md)

> Mirror your Android phone to a Linux desktop with a small always-on-top control bar:
> screen on/off, lock, volume, audio routing, recording, screenshots, resolution and bitrate.
> Built on [scrcpy](https://github.com/Genymobile/scrcpy). No root, no system modification.

It wraps a scrcpy session with a compact control surface, so common device operations
(display power, lock state, volume, audio routing, recording, screenshots, stream settings)
do not require typing commands or switching windows.

---

## Features

| Feature | Notes |
| --- | --- |
| Mirroring + mouse/keyboard | scrcpy 5.x over USB or wireless adb |
| Screen on/off | Toggles the **display only** — device stays awake and unlocked, mirroring keeps working |
| Lock | Really locks the device (`keyevent 26`), separate from the display toggle |
| Volume slider | Controls the **computer's** output volume (0–100%), 80 ms debounce |
| Audio routing | `USB` (scrcpy audio) ↔ `Bluetooth` (A2DP); adb audio is disabled in BT mode to avoid doubling |
| One-way call audio | In HFP mode the PC microphone is muted by default, so you only hear the phone |
| Recording | One-click start/stop, MKV (h264 + opus), blinking timer, stop returns in ~0.5 s |
| Screenshot | Captures the screen and puts it in the clipboard, ~**0.9 s** (raw grab + local encoding) |
| Settings | Resolution / frame rate / bitrate, session restarts automatically |
| Bluetooth watchdog | User-level systemd service: reconnects on drop, self-heals pairing, notifies you |
| Navigation | Back / Home / Recents |
| Rotate screen | Cycles 0/90/180/270, turns auto-rotate off |
| Brightness | − / + buttons (0–255, step configurable) |
| Install APK | File chooser → `adb install -r` |
| Push file | File chooser → `/sdcard/Download/` |
| Send text | ASCII text → `adb shell input text` |

---

## Requirements

- Python 3.10+, PyGObject + GTK 3, Pillow
- `adb` ([platform-tools](https://developer.android.com/tools/releases/platform-tools))
- `scrcpy` 2.0+ (tested with 5.0.1)
- Optional: `wl-clipboard` (Wayland clipboard), `bluez` + `pipewire` (Bluetooth audio), `notify-send`

Fedora:

```bash
sudo dnf install python3-gobject gtk3 python3-pillow android-tools wl-clipboard
sudo dnf copr enable zeno/scrcpy -y && sudo dnf install scrcpy   # scrcpy was dropped from Fedora repos
```

---

## Layout

```text
phone-mirror/
├── 控制栏.py               GTK3 control bar (owns the scrcpy session)
├── pmirror/                   internal package
│   ├── config.py              settings load/save and option lists
│   ├── adbctl.py              adb calls, key events, rotation, brightness, install, push
│   ├── audio.py               computer volume, clipboard image, BT state
│   ├── media.py               screenshot capture and recording process handling
│   └── session.py             scrcpy argument builder
├── bin/
│   ├── mirror.sh             launcher: pick device → start the bar
│   ├── scrcpy                scrcpy wrapper (library + server paths)
│   ├── bt-audio.sh           Bluetooth: discoverable / reconnect / status / one-way mic / repair
│   ├── bt-agent.py           auto-confirming BlueZ pairing agent
│   ├── bt-pair.py            D-Bus pairing (avoids bluetoothctl's interactive prompt)
│   ├── bt-class.sh           tries to advertise as an audio device (optional; most firmwares refuse)
│   └── bt-watchdog.sh        Bluetooth watchdog (used by the systemd user service)
├── 安装图标.sh
├── 手机投屏.desktop.example
└── README.md
```

---

## Install

```bash
git clone https://github.com/xiaokeroar/phone-mirror.git
cd phone-mirror
./安装图标.sh       # installs the .desktop entry with the correct path
```

`bin/scrcpy` expects `scrcpy-app/` and `platform-tools/` next to it. If you use a system scrcpy,
edit the path inside that wrapper.

---

## Usage

1. Enable Developer options → USB debugging, plug in and allow the prompt (or `adb connect <ip>:5555`);
2. Launch **手机投屏** from the application menu;
3. Everything in the bar applies immediately; closing the mirror closes the bar.

The extra actions live in the **⋯** popover on the right of the bar; the bar itself stays compact.
The main controls stay on the bar itself.

Command line:

```bash
./bin/scrcpy -s <serial> --record=demo.mkv
./bin/mirror.sh
```

---

## Bluetooth audio

```bash
./bin/bt-audio.sh on|status|fix
./bin/bt-audio.sh audio on|off|mic-off|mic-on
python3 bin/bt-pair.py <MAC>        # pair; never use bluetoothctl pair
```

Notes:

- **Do not use `bluetoothctl pair`**: it steals the default agent and asks `Confirm passkey (yes/no)`,
  which always times out in a script;
- **Do not add `module-loopback`**: PipeWire's `audio-gateway` already plays phone audio on the default
  output; a loopback would play it twice;
- `br-connection-key-missing` usually means the phone dropped its bond while the PC kept the record —
  run `bt-audio.sh fix`, then pair again on the phone;
- If pairing never even shows a dialog (`LMP Response Timeout` in `btmon`), reset Bluetooth on the phone
  and keep the adapter name stable.

### Watchdog

```bash
systemctl --user status phone-mirror-bt.service
tail -f ~/.cache/手机投屏-bt-watch.log
```

Checks every 60 s: reconnects when dropped; on `key-missing` / `Authentication*` / `Page Timeout` it clears
the local record, starts the auto-confirming agent, becomes discoverable and waits for the phone (with a
desktop notification). It also keeps the adapter alias fixed.

---

## Limitations

- Single device (use [QtScrcpy](https://github.com/barry-ran/QtScrcpy) or [Escrcpy](https://github.com/viarot-org/escrcpy) for multi-device);
- Screen-off relies on scrcpy's `--turn-screen-off`; some ROMs ignore it;
- Bluetooth audio depends on PipeWire's `audio-gateway`;
- Some Realtek combo cards fail LMP pairing with certain phones; resetting phone Bluetooth or using a USB
  dongle is the fix.

---

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `dnf install scrcpy` finds nothing | Dropped from Fedora repos; use COPR or build it |
| `Multiple (2) ADB devices` | USB and Wi-Fi both connected; add `-d` or `-e` |
| `'/usr/share/scrcpy/scrcpy-server' does not exist` | Unpacked builds must go through `bin/scrcpy` |
| `br-connection-key-missing` | `./bin/bt-audio.sh fix` |
| No Bluetooth sound | check `pactl list sink-inputs` for a `(codec AAC)` stream |
| Hearing yourself in the headset | `bt-audio.sh audio mic-off` |

---

## Credits

- [scrcpy](https://github.com/Genymobile/scrcpy)
- [PyGObject](https://pygobject.gnome.org/) / GTK3
- PipeWire / WirePlumber
