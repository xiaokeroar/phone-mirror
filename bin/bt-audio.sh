#!/usr/bin/env bash
# 让电脑当蓝牙音箱：手机的声音经 A2DP 传到电脑播放
# 用法: bt-audio.sh on|off|status|connect
set -uo pipefail

ADAPTER=$(bluetoothctl list 2>/dev/null | awk 'NR==1{print $2}')
if [ -z "${ADAPTER:-}" ]; then
    echo "没有找到蓝牙适配器"
    exit 1
fi

paired_devices() {
    bluetoothctl devices 2>/dev/null | awk '{print $2}'
}

connected_mac() {
    for mac in $(paired_devices); do
        if bluetoothctl info "$mac" 2>/dev/null | grep -q "Connected: yes"; then
            echo "$mac"
            return 0
        fi
    done
    return 1
}

IDFILE="${XDG_CACHE_HOME:-$HOME/.cache}/手机投屏-bt-loopback"

bt_src() {
    pw-dump 2>/dev/null | grep -oE '"node.name": "bluez_input\.[^"]+"' | head -1 | sed 's/.*: "//;s/"$//'
}

mic_off() {
    pactl set-source-mute @DEFAULT_SOURCE@ 1 2>/dev/null && echo "已静音电脑麦克风（通话单向：只听手机）"
}

mic_on() {
    pactl set-source-mute @DEFAULT_SOURCE@ 0 2>/dev/null && echo "已恢复电脑麦克风"
}

audio_on() {
    # PipeWire 的 audio-gateway 会把手机音频自动播到默认输出，
    # 这里只做检查，绝不能再加环回（加了就是两份声音）。
    mic_off >/dev/null
    if pactl list sink-inputs 2>/dev/null | grep -q "codec AAC\|codec SBC\|codec AptX\|bluez_input"; then
        echo "手机音频已在默认输出播放"
    else
        echo "已就绪：手机开始放声音时，PipeWire 会自动播到默认输出"
    fi
    # 清理历史遗留的环回（旧版本会加）
    local m
    for m in $(pactl list short modules 2>/dev/null | awk '/module-loopback/ && /bluez_input/ {print $1}'); do
        pactl unload-module "$m" 2>/dev/null
        echo "已移除多余的蓝牙环回（模块 $m）"
    done
}

bt_sink() {
    pactl list short sinks 2>/dev/null | awk '/bluez/{print $2; exit}'
}

status() {
    local mac
    mac=$(connected_mac || true)
    if [ -n "${mac:-}" ]; then
        echo "设备: $(bluetoothctl info "$mac" | awk -F': ' '/Name:/{print $2; exit}')  ($mac)"
    else
        echo "设备: 未连接"
    fi
    local sink
    sink=$(bt_sink || true)
    if [ -n "${sink:-}" ]; then
        echo "音频接收: $sink"
        pactl list sinks 2>/dev/null | awk -v s="$sink" '
            $0 ~ "Name: "s {found=1}
            found && /Mute:/ {print "静音: "$2; exit}'
    else
        local src
        src=$(bt_src)
        if [ -n "$src" ]; then
            echo "音频接收: $src（采集源，经环回输出）"
        else
            echo "音频接收: 尚未建立（手机还没用蓝牙送声音）"
        fi
    fi
}

case "${1:-status}" in
on)
    bluetoothctl power on >/dev/null 2>&1
    bluetoothctl pairable on >/dev/null 2>&1
    bluetoothctl discoverable-timeout 0 >/dev/null 2>&1
    bluetoothctl discoverable on >/dev/null 2>&1
    echo "适配器 $ADAPTER 已开启可被发现（名称 fedora，常开，切回 USB 路由时自动关闭）"
    echo "请到手机：设置 → 蓝牙 → 搜索并配对我的电脑「fedora」"
    # 已配对过的设备直接尝试回连
    for mac in $(paired_devices); do
        bluetoothctl trust "$mac" >/dev/null 2>&1
        bluetoothctl connect "$mac" >/dev/null 2>&1
    done
    status
    ;;
off)
    bluetoothctl discoverable off >/dev/null 2>&1
    bluetoothctl discoverable-timeout 180 >/dev/null 2>&1
    echo "已关闭可被发现"
    ;;
fix)
    # 修复 br-connection-key-missing：清掉本机半配对记录，然后进入等待配对
    echo "检测/清除本机残留配对…"
    for mac in $(bluetoothctl devices 2>/dev/null | awk '{print $2}'); do
        bluetoothctl disconnect "$mac" >/dev/null 2>&1
        bluetoothctl remove "$mac" >/dev/null 2>&1
        echo "  已移除 $mac"
    done
    echo "请在手机上：设置 → 蓝牙 → 删掉电脑那条记录，然后保持该页面打开"
    exec "$0" watch "${2:-300}"
    ;;
pair)
    # 重新配对：手机上要先删掉旧的 fedora 记录，并保持蓝牙设置页打开
    mac="${2:-}"
    bluetoothctl power on >/dev/null 2>&1
    bluetoothctl agent on >/dev/null 2>&1
    if [ -z "${mac}" ]; then
        echo "扫描 15 秒（请让手机蓝牙设置页保持打开）…"
        timeout 17 bluetoothctl --timeout 15 scan on >/dev/null 2>&1
        mac=$(bluetoothctl devices 2>/dev/null | awk 'tolower($0) ~ /honor|huawei|phone/ {print $2; exit}')
    fi
    if [ -z "${mac}" ]; then
        echo "没扫描到手机。请在手机上保持「蓝牙」设置页打开（此时才可被发现），再重试。"
        exit 1
    fi
    echo "目标设备: $mac"
    echo "手机若弹出配对请求，请点「配对」"
    timeout 40 bluetoothctl pair "$mac" 2>&1 | grep -vE "\[.*\]#" | tail -4
    bluetoothctl trust "$mac" >/dev/null 2>&1
    timeout 25 bluetoothctl connect "$mac" >/dev/null 2>&1
    sleep 2
    bluetoothctl info "$mac" | grep -E "Paired:|Bonded:|Connected:"
    if pactl list short sinks 2>/dev/null | grep -q bluez; then
        echo "音频节点: $(pactl list short sinks | awk '/bluez/{print $2; exit}')"
    else
        echo "音频节点: 未建立（A2DP 还没连上）"
    fi
    ;;
agent)
    # 注册配对代理并常驻：让「手机主动配对电脑」时能自动确认（Just Works）
    secs="${2:-300}"
    echo "配对代理已启动，保持 ${secs} 秒；现在可用手机搜索并配对「fedora」"
    {
        echo "agent on"
        echo "default-agent"
        echo "power on"
        echo "pairable on"
        echo "discoverable-timeout 0"
        echo "discoverable on"
        sleep "$secs"
        echo "quit"
    } | bluetoothctl > /tmp/bt-agent.log 2>&1
    echo "代理退出"; status
    ;;
watch)
    # 等手机出现→用自带自动确认代理的 bt-pair.py 配对（不要用 bluetoothctl pair，它会抢代理问 yes/no）
    total="${2:-120}"
    echo "等待手机出现（最多 ${total} 秒，保持手机蓝牙设置页打开）…"
    for _ in $(seq 1 $((total / 10))); do
        timeout 12 bluetoothctl --timeout 10 scan on >/dev/null 2>&1
        mac=$(bluetoothctl devices 2>/dev/null | awk 'tolower($0) ~ /honor|huawei/ {print $2; exit}')
        if [ -n "${mac:-}" ]; then
            echo "$(date +%H:%M:%S) 发现 $mac，开始配对"
            if python3 "$(dirname "$0")/bt-pair.py" "$mac" | tail -8; then
                mac2=$(pactl list sink-inputs 2>/dev/null | grep -c "codec ")
                echo "配对流程结束（音频流: ${mac2:-0}）"
                exit 0
            fi
        fi
        sleep 3
    done
    echo "超时：没等到手机。请确认手机蓝牙已开、设置页保持打开。"
    exit 1
    ;;
connect)
    for mac in $(paired_devices); do
        bluetoothctl trust "$mac" >/dev/null 2>&1
        bluetoothctl connect "$mac" >/dev/null 2>&1
    done
    status
    ;;
audio)
    case "${2:-on}" in
        on)  audio_on ;;
        off) audio_off ;;
        mic-off) mic_off ;;
        mic-on)  mic_on ;;
        *)   echo "用法: $0 audio on|off|mic-off|mic-on"; exit 1 ;;
    esac
    ;;
status)
    status
    ;;
*)
    echo "用法: $0 on|off|status|connect|pair|watch|agent|audio on|off"
    exit 1
    ;;
esac
