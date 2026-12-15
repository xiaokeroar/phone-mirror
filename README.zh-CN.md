# 手机投屏 — Linux 桌面上的安卓设备控制条

[English](README.md) | **简体中文**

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
| 导航键 | 返回 / 主页 / 最近任务 |
| 旋转屏幕 | 0/90/180/270 循环，会关闭自动旋转 |
| 亮度 | − / + 按钮（0–255，步长可配） |
| 安装 APK | 选文件 → `adb install -r` |
| 推送文件 | 选文件 → `/sdcard/Download/` |
| 发送文字 | ASCII 文本 → `adb shell input text` |

## 安装与使用

```bash
git clone https://github.com/xiaokeroar/phone-mirror.git
cd phone-mirror
./安装图标.sh
```

右侧的 **⋯** 弹出更多操作，主控制条保持紧凑。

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
