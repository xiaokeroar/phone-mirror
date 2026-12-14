#!/usr/bin/env bash
# 把适配器类别改成音频设备（耳机）。
# 关键：BlueZ 只在「它自己把适配器上电」时才下发 Class（adapter_powered -> set_dev_class），
# 所以必须先断电、再重启 bluetoothd，让它自己上电。
# 用法: sudo bash bin/bt-class.sh [0x240404]
set -uo pipefail

WANT="${1:-0x240404}"
CONF=/etc/bluetooth/main.conf

cur() { bluetoothctl show 2>/dev/null | awk '/Class:/{print $2; exit}'; }

if [ "$(id -u)" -ne 0 ]; then
    echo "需要 root：sudo bash $0 ${WANT}"
    exit 1
fi

# 1) 确保 main.conf 里有 Class
if grep -qE "^Class =" "$CONF"; then
    sed -i "s/^Class =.*/Class = ${WANT}/" "$CONF"
else
    sed -i "/^\[General\]/a Class = ${WANT}" "$CONF"
fi
echo "main.conf: $(grep -E '^Class =' "$CONF")"

# 2) 让适配器断电（此时 bluetoothd 还在，允许通过 D-Bus 关电）
bluetoothctl power off >/dev/null 2>&1
btmgmt power off >/dev/null 2>&1
sleep 1

# 3) 重启 bluetoothd，让它按 main.conf 重新初始化
systemctl restart bluetooth
sleep 3

# 4) 通过 bluetoothd 上电（这一步才会触发下发 Class）
for i in 1 2 3 4 5 6; do
    bluetoothctl power on >/dev/null 2>&1
    sleep 1
    now=$(cur)
    [ -n "$now" ] && [ "$now" != "0x00000000" ] && break
done

now=$(cur)
echo "设置后类别: ${now}"
if [ "$now" = "$WANT" ] || [ "$now" = "0x00${WANT#0x}" ]; then
    echo "✅ 成功：手机现在会把本机当成音频设备（耳机）"
else
    echo "⚠️  仍是 ${now}。可能原因："
    echo "   - 该控制器固件不支持 Set Dev Class"
    echo "   - AutoEnable 未开启，bluetoothd 没有自己上电（可在 main.conf 加 AutoEnable=true 再试）"
fi

bluetoothctl pairable on >/dev/null 2>&1
bluetoothctl discoverable-timeout 0 >/dev/null 2>&1
bluetoothctl discoverable on >/dev/null 2>&1
echo "已打开可被发现，可以重新配对了。"
