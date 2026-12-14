# 手机投屏 · Linux 上的 AnLink 替代品

> 在 Linux 桌面把安卓手机投屏到电脑，并配一条置顶快捷栏：亮屏/关屏、锁屏、音量、声音路由、录制、截图、分辨率与码率。
> 基于 [scrcpy](https://github.com/Genymobile/scrcpy)，不修改系统、不需要 root。

AnLink 只出 Windows 版、2022 年后停更，在 Android 12 上已不能操作；这个项目把它的常用能力在 Linux 上重做了一遍。

---

## 功能

| 能力 | 说明 |
| --- | --- |
| 投屏 + 键鼠控制 | scrcpy 5.x，USB 或无线 adb |
| 亮屏 / 关屏 | **只开关显示屏**：手机保持唤醒、不锁屏，投屏继续可用 |
| 锁屏 | 真正熄屏并上锁（`keyevent 26`），与上面的「关屏」区分 |
| 音量滑块 | 拖动条直接调电脑输出音量（0–100%），防抖 80 ms |
| 声音路由 | `USB`（scrcpy 音频）↔ `蓝牙`（A2DP），蓝牙下自动关 adb 音频避免双份 |
| 单向通话 | 蓝牙 HFP 时默认静音电脑麦克风，只听手机，防回授 |
| 录制 | 一键开始/停止，MKV（h264 + opus），按钮闪烁计时，停止 0.5 s 内返回 |
| 截图 | 截当前画面并入剪贴板，约 **0.9 s**（raw 抓取 + 本地编码） |
| 设置 | 分辨率 / 帧率 / 码率，改完自动重连会话 |
| 蓝牙看门狗 | 用户级 systemd 服务：掉线重连，异常自动修复并通知 |

---

## 依赖

- Python 3.10+、PyGObject + GTK 3、Pillow
- `adb`（[platform-tools](https://developer.android.com/tools/releases/platform-tools)）
- `scrcpy` 2.0+（本项目用 5.0.1 验证）
- 可选：`wl-clipboard`（Wayland 剪贴板）、`bluez` + `pipewire`（蓝牙音频）、`notify-send`

Fedora 示例：

```bash
sudo dnf install python3-gobject gtk3 python3-pillow android-tools wl-clipboard
sudo dnf copr enable zeno/scrcpy -y && sudo dnf install scrcpy   # Fedora 官方源已无 scrcpy
```

---

## 目录结构

```text
phone-mirror/
├── 控制栏.py              GTK3 快捷栏（核心，自己托管 scrcpy 会话）
├── bin/
│   ├── mirror.sh           启动器：挑设备 → 拉起快捷栏
│   ├── scrcpy              scrcpy 包装（库路径 + server 路径）
│   ├── bt-audio.sh         蓝牙：可被发现 / 回连 / 状态 / 单向麦克风 / 修复
│   ├── bt-agent.py         自动确认的 BlueZ 配对代理
│   ├── bt-pair.py          D-Bus 直接配对（绕开 bluetoothctl 的交互式确认）
│   ├── bt-class.sh         把本机伪装成音频设备（可选，多数固件会拒绝）
│   └── bt-watchdog.sh      蓝牙看门狗（配合 systemd 用户服务）
├── 安装图标.sh
├── 手机投屏.desktop.example
└── README.md
```

---

## 安装

```bash
git clone https://github.com/xiaokeroar/phone-mirror.git
cd phone-mirror
./安装图标.sh      # 把 .desktop 写进应用菜单（路径自动替换）
```

`bin/scrcpy` 默认期望同级有 `scrcpy-app/` 与 `platform-tools/`；用系统 scrcpy 时改该文件里的路径即可。

---

## 使用

1. 手机开「USB 调试」，插线并允许（或 `adb connect <ip>:5555`）；
2. 双击应用菜单里的 **手机投屏**；
3. 快捷栏全部操作即时生效，关掉投屏窗口快捷栏自动退出。

命令行：

```bash
./bin/scrcpy -s <serial> --record=demo.mkv
./bin/mirror.sh
```

---

## 蓝牙音频

```bash
./bin/bt-audio.sh on|status|fix
./bin/bt-audio.sh audio on|off|mic-off|mic-on
python3 bin/bt-pair.py <MAC>        # 配对（不要用 bluetoothctl pair）
```

要点：

- **配对不要用 `bluetoothctl pair`**：它会抢走默认 agent 并交互式问 `Confirm passkey (yes/no)`，脚本里必然超时；
- **不要加 `module-loopback`**：PipeWire 的 `audio-gateway` 已把手机音频自动播到默认输出，再加就是两份声音；
- 遇到 `br-connection-key-missing`：多半是手机侧清了配对而电脑仍留记录，`bt-audio.sh fix` 后手机重配；
- 若配对连弹窗都没有（抓包见 `LMP Response Timeout`），在手机上**重置蓝牙**，并把电脑蓝牙名保持固定。

### 看门狗（防复发）

```bash
systemctl --user status phone-mirror-bt.service
tail -f ~/.cache/手机投屏-bt-watch.log
```

每 60 秒检查一次：掉线重连；`key-missing` / `Authentication*` / `Page Timeout` 时自动清记录、起代理、
打开可被发现并等手机配对（弹通知）；同时把适配器名字守回固定值。

---

## 已知限制

- 单设备（多设备请用 [QtScrcpy](https://github.com/barry-ran/QtScrcpy) 或 [Escrcpy](https://github.com/viarot-org/escrcpy)）；
- 「关屏」依赖 scrcpy 的 `--turn-screen-off`，个别 ROM 会忽略；
- 蓝牙音频依赖 PipeWire 的 `audio-gateway`；
- 部分 Realtek 组合卡与某些手机在 LMP 层握手异常，只能靠手机侧重置蓝牙或换 USB 适配器。

---

## 排错

| 现象 | 处理 |
| --- | --- |
| `dnf install scrcpy` 找不到包 | Fedora 已移除，用 COPR 或自行编译 |
| `Multiple (2) ADB devices` | 同时连着 USB 和无线，加 `-d` / `-e` |
| `'/usr/share/scrcpy/scrcpy-server' does not exist` | 解包版必须走 `bin/scrcpy` |
| `br-connection-key-missing` | `./bin/bt-audio.sh fix` |
| 蓝牙没声音 | `pactl list sink-inputs` 看有没有 `(codec AAC)` 流 |
| 耳机里听到自己 | `bt-audio.sh audio mic-off` |

---

## 致谢

- [scrcpy](https://github.com/Genymobile/scrcpy)
- [PyGObject](https://pygobject.gnome.org/) / GTK3
- PipeWire / WirePlumber
