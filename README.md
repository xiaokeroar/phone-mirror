# 手机投屏 · Linux 上的 AnLink 替代品

> 在 Linux 桌面把安卓手机投屏到电脑，并配一条置顶快捷栏：亮屏/关屏、锁屏、音量、声音路由、录制、截图、分辨率与码率。
> 基于 [scrcpy](https://github.com/Genymobile/scrcpy)，不修改系统、不需要 root。

AnLink 只出 Windows 版、2022 年后停更，在 Android 12 上已不能操作；这个项目把它的常用能力在 Linux 上重做了一遍。

---

## 功能

| 能力 | 说明 |
| --- | --- |
| 投屏 + 键鼠控制 | scrcpy 5.x，USB 或无线 adb |
| 亮屏 / 关屏 | 只开关**显示屏**，手机保持唤醒、不锁屏，投屏继续可用 |
| 锁屏 | 立即熄屏并上锁 |
| 音量 | 拖动条直接调节电脑输出音量（0–100%） |
| 声音路由 | `USB`（scrcpy 音频）↔ `蓝牙`（A2DP），蓝牙模式下自动关闭 adb 音频避免双份 |
| 蓝牙通话 | 手机当 Audio Gateway，电脑收通话音频；默认静音电脑麦克风做到单向，防回授 |
| 录制 | 一键开始/停止，存 MKV（h264 + opus），按钮显示闪烁计时 |
| 截图 | 截当前画面并写入剪贴板，约 0.9 s（走 raw 抓取 + 本地编码） |
| 设置 | 分辨率 / 帧率 / 码率，改完自动重连 |

快捷栏外观：

```
● 1234ABCD │ 关屏 │ 🔒 │ 音量 [═══╪───] 42% │ 声音 ━━● │ 🔊 蓝牙● │ ● REC 00:12 │ 📷 │ ⚙ │ ✕
```

---

## 依赖

- Python 3.10+
- PyGObject + GTK 3（`python3-gobject`、`gtk3`）
- Pillow（截图本地编码）
- `adb`（[platform-tools](https://developer.android.com/tools/releases/platform-tools)）
- `scrcpy` 2.0+（本项目用 5.0.1 验证；Debian/Ubuntu 可直接装，Fedora 官方源已移除，可用 COPR）
- 可选：`wl-clipboard`（Wayland 剪贴板）、`bluez` + `pipewire`（蓝牙音频）、`notify-send`

Fedora 安装示例：

```bash
sudo dnf install python3-gobject gtk3 python3-pillow android-tools wl-clipboard
# Fedora 45 没有 scrcpy 包，用 COPR：
sudo dnf copr enable zeno/scrcpy -y && sudo dnf install scrcpy
```

---

## 目录结构

```text
phone-mirror/
├── 控制栏.py            GTK3 快捷栏（核心，自己托管 scrcpy 会话）
├── bin/
│   ├── mirror.sh         启动器：挑设备 → 拉起快捷栏
│   ├── scrcpy            scrcpy 包装脚本（设置库路径与 server 路径）
│   ├── bt-audio.sh       蓝牙音频：可被发现 / 回连 / 状态 / 单向麦克风
│   ├── bt-agent.py       自动确认的 BlueZ 配对代理
│   ├── bt-pair.py        D-Bus 直接配对（不经过 bluetoothctl）
│   └── bt-headset-mode.sh 把本机伪装成蓝牙耳机（需 root，可选）
├── 安装图标.sh          把 .desktop 写进应用菜单
├── 手机投屏.desktop.example
└── README.md
```

`bin/scrcpy` 默认期望同级目录有 `scrcpy-app/`（解包出来的 scrcpy）与 `platform-tools/`（adb）。
如果你用系统安装的 scrcpy，把该文件里的 `SCRCPY` 路径改掉即可。

---

## 安装

```bash
git clone https://github.com/xiaokeroar/phone-mirror.git
cd phone-mirror

# 1) 准备 adb 与 scrcpy（二选一）
#    a. 用系统包：sudo dnf install android-tools scrcpy（或 apt）
#    b. 免 root 解包：把 scrcpy 与 platform-tools 放到 ./scrcpy-app/ 与 ./platform-tools/

# 2) 装桌面图标（把 .desktop.example 里的路径改成你的实际路径）
./安装图标.sh
```

---

## 使用

1. 手机打开「开发者选项 → USB 调试」，插线并允许调试（或 `adb connect <ip>:5555` 走无线）；
2. 双击应用菜单里的 **手机投屏**；
3. 手机上若弹「允许 USB 调试」，点允许。

之后快捷栏所有操作都即时生效，关掉投屏窗口快捷栏会自动退出。

命令行走廊（不进图形界面）：

```bash
./bin/scrcpy -s <serial> --record=demo.mkv     # 投屏并录制
./bin/mirror.sh                                # 等价于双击图标
```

---

## 蓝牙音频

```bash
./bin/bt-audio.sh on          # 可被发现 + 回连已配对设备
./bin/bt-audio.sh status      # 看连接与音频节点
./bin/bt-audio.sh audio on    # 检查/清理环回（音频由 PipeWire 自动播放）
./bin/bt-audio.sh audio mic-off   # 单向：只听手机，不回传电脑麦克风
./bin/bt-audio.sh fix         # 修 br-connection-key-missing：清残留 + 等待重配
```

要点：

- **配对不要用 `bluetoothctl pair`**，它会抢走默认 agent 并交互式问 `Confirm passkey (yes/no)`，脚本里必然超时；用 `bt-pair.py`。
- **不要自己加 `module-loopback`**：PipeWire 1.6 的 `audio-gateway` 配置已经把手机音频自动播到默认输出，再加环回就是两份声音。
- 通话时手机会从 A2DP 切到 HFP，节点会重建，属正常现象。

---

## 已知限制

- 单设备（多设备请用 [QtScrcpy](https://github.com/barry-ran/QtScrcpy) 或 [Escrcpy](https://github.com/viarot-org/escrcpy)）；
- 「关屏」依赖 scrcpy 的 `--turn-screen-off`，个别 ROM 会忽略该调用；
- 蓝牙音频依赖 PipeWire 的 `audio-gateway`，老版本 PipeWire 需要自行配置 `bluez5.roles`；
- 截图耗时受手机端编码能力影响，USB 下更快。

---

## 排错

| 现象 | 处理 |
| --- | --- |
| `dnf install scrcpy` 找不到包 | Fedora 已移除该包，用 COPR 或自行编译 |
| `Multiple (2) ADB devices` | 同时连着 USB 和无线，加 `-d`（USB）或 `-e`（无线） |
| `'/usr/share/scrcpy/scrcpy-server' does not exist` | 解包版必须用 `bin/scrcpy` 包装脚本 |
| `br-connection-key-missing` | 一侧丢失链路密钥，`./bin/bt-audio.sh fix` 后手机重配 |
| 蓝牙没声音 | 确认 PipeWire 在跑、`pactl list sink-inputs` 里有 `(codec AAC)` 流 |
| 耳机里听到自己的声音 | HFP 天生双向，`bt-audio.sh audio mic-off` 做单向 |

---

## 致谢

- [scrcpy](https://github.com/Genymobile/scrcpy) —— 投屏与音频转发内核
- [PyGObject](https://pygobject.gnome.org/) / GTK3 —— 快捷栏界面
- PipeWire / WirePlumber —— 蓝牙音频路由
