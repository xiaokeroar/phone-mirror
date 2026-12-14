# Phone Mirror — an AnLink alternative for Linux

> Mirror your Android phone to a Linux desktop with a small always-on-top control bar:
> screen on/off, lock, volume, audio routing, recording, screenshots, resolution and bitrate.
> Built on [scrcpy](https://github.com/Genymobile/scrcpy). No root, no system modification.

AnLink is Windows-only and has been unmaintained since 2022; it no longer works with Android 12+.
This project rebuilds its day-to-day features for Linux.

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

---

# 中文说明

> 在 Linux 桌面把安卓手机投屏到电脑，并配一条置顶快捷栏：亮屏/关屏、锁屏、音量、声音路由、录制、截图、分辨率与码率。
> 基于 scrcpy，不需要 root，不改系统。

## 功能

| 能力 | 说明 |
| --- | --- |
| 投屏 + 键鼠控制 | scrcpy 5.x，USB 或无线 adb |
| 亮屏 / 关屏 | **只开关显示屏**，手机保持唤醒、不锁屏，投屏继续可用 |
| 锁屏 | 真正熄屏上锁（`keyevent 26`），与关屏区分 |
| 音量滑块 | 调**电脑**输出音量（0–100%），拖动防抖 80 ms |
| 声音路由 | `USB`（scrcpy 音频）↔ `蓝牙`（A2DP），蓝牙下自动关 adb 音频避免双份 |
| 单向通话 | 蓝牙 HFP 时默认静音电脑麦克风，只听手机，防回授 |
| 录制 | 一键开始/停止，MKV（h264 + opus），闪烁计时，停止 0.5 s 内返回 |
| 截图 | 截屏并入剪贴板，约 **0.9 s**（raw 抓取 + 本地编码） |
| 设置 | 分辨率 / 帧率 / 码率，改完自动重连 |
| 蓝牙看门狗 | 用户级 systemd 服务：掉线重连、异常自愈并通知 |

## 安装与使用

```bash
git clone https://github.com/xiaokeroar/phone-mirror.git
cd phone-mirror
./安装图标.sh
```

1. 手机打开「USB 调试」，插线允许调试（或 `adb connect <ip>:5555`）；
2. 从应用菜单启动「手机投屏」；
3. 快捷栏的操作即时生效，关掉投屏窗口快捷栏自动退出。

## 蓝牙

```bash
./bin/bt-audio.sh on|status|fix
./bin/bt-audio.sh audio on|off|mic-off|mic-on
python3 bin/bt-pair.py <MAC>        # 配对，不要用 bluetoothctl pair
```

- 不要用 `bluetoothctl pair`：会抢默认 agent 并交互式问 yes/no，脚本里必然超时；
- 不要加 `module-loopback`：PipeWire 的 `audio-gateway` 已自动把手机音频播到默认输出，再加就是两份；
- `br-connection-key-missing`：多是手机侧清了配对，`bt-audio.sh fix` 后重配；
- 连配对弹窗都没有（`btmon` 里 `LMP Response Timeout`）：在手机上重置蓝牙，并保持电脑蓝牙名固定。

看门狗：

```bash
systemctl --user status phone-mirror-bt.service
tail -f ~/.cache/手机投屏-bt-watch.log
```

每 60 秒检查一次：掉线重连；`key-missing` / `Authentication*` / `Page Timeout` 时清记录、起代理、
打开可被发现并等手机配对（弹通知），同时把适配器名字守回固定值。

## 限制

- 单设备；
- 「关屏」依赖 `--turn-screen-off`，个别 ROM 忽略；
- 蓝牙音频依赖 PipeWire 的 `audio-gateway`；
- 部分 Realtek 组合卡与某些手机 LMP 握手异常，需重置手机蓝牙或换 USB 适配器。
