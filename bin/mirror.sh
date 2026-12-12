#!/usr/bin/env bash
# 双击即投屏：自动挑一台已授权设备（优先 USB，其次无线），由快捷栏托管 scrcpy 会话
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
export PATH="$PWD/platform-tools:$PATH"
adb start-server >/dev/null 2>&1

usb=$(adb devices | awk '$2=="device" && $1 !~ /:/ {print $1; exit}')
tcp=$(adb devices | awk '$2=="device" && $1 ~ /:/ {print $1; exit}')
target="${usb:-$tcp}"

if [ -z "$target" ]; then
    msg="没有检测到已授权的设备。\n\n请确认：\n1. 手机已插线\n2. 已开启「USB 调试」\n3. 手机上点了「允许」"
    if command -v zenity >/dev/null; then
        zenity --error --title="手机投屏" --text="$msg"
    elif command -v notify-send >/dev/null; then
        notify-send "手机投屏" "没有检测到已授权的设备"
    fi
    exit 1
fi

export GDK_BACKEND=x11
exec python3 "$PWD/控制栏.py" --serial "$target" --launch
