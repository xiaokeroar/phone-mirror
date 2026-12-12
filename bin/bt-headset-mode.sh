#!/usr/bin/env bash
# 把本机蓝牙的「设备类别」伪装成耳机，让手机像连耳机一样连接并送通话音频
# 用法: sudo bash bin/bt-headset-mode.sh on|off|status
set -uo pipefail

CONF=/etc/bluetooth/main.conf
HEADPHONE_CLASS=0x240404   # Audio+Telephony 服务，Major=Audio/Video，Minor=Wearable Headset

need_root() {
    if [ "$(id -u)" -ne 0 ]; then
        echo "需要 root：请用  sudo bash $0 $1"
        exit 1
    fi
}

current_class() {
    bluetoothctl show 2>/dev/null | awk -F'[()]' '/Class:/{print $2; exit}'
}

case "${1:-status}" in
on)
    need_root on
    cp -n "$CONF" "${CONF}.bak" 2>/dev/null || true
    sed -i '/^Class *=/d' "$CONF"
    if grep -q '^\[General\]' "$CONF"; then
        sed -i "/^\[General\]/a Class = ${HEADPHONE_CLASS}" "$CONF"
    else
        printf '[General]\nClass = %s\n' "$HEADPHONE_CLASS" >> "$CONF"
    fi
    systemctl restart bluetooth
    sleep 2
    bluetoothctl power on >/dev/null 2>&1
    bluetoothctl pairable on >/dev/null 2>&1
    bluetoothctl discoverable-timeout 0 >/dev/null 2>&1
    bluetoothctl discoverable on >/dev/null 2>&1
    echo "已切换为耳机类别：$(current_class)（备份 ${CONF}.bak）"
    echo "手机上请先删掉旧记录，再重新配对。"
    ;;
off)
    need_root off
    sed -i '/^Class *=/d' "$CONF"
    systemctl restart bluetooth
    sleep 2
    echo "已恢复默认类别：$(current_class)"
    ;;
status)
    echo "设备类别: $(current_class)"
    echo "名称: $(bluetoothctl show 2>/dev/null | awk -F': ' '/Name:/{print $2; exit}')"
    echo "可发现: $(bluetoothctl show 2>/dev/null | awk -F': ' '/Discoverable:/{print $2; exit}')"
    echo "已配对设备:"
    bluetoothctl devices 2>/dev/null | sed 's/^/  /' || echo "  （无）"
    pactl list short sinks 2>/dev/null | grep bluez | sed 's/^/  音频节点: /' || echo "  音频节点: 未建立"
    ;;
*)
    echo "用法: sudo bash $0 on|off|status"
    exit 1
    ;;
esac
