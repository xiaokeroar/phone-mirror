#!/usr/bin/env bash
# 蓝牙看门狗：保持手机连接，掉线自动重连，遇到 key-missing / 配对异常自动进入修复流程并通知
# 由 systemd 用户服务 phone-mirror-bt.service 常驻
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}/手机投屏/bt.conf"
LOG="${XDG_CACHE_HOME:-$HOME/.cache}/手机投屏-bt-watch.log"
STATE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}"

mkdir -p "$(dirname "$CONF")" "$(dirname "$LOG")"

# 目标设备：优先读配置，否则取当前已知的第一台手机
if [ -f "$CONF" ]; then
    # shellcheck disable=SC1090
    . "$CONF"
fi
if [ -z "${MAC:-}" ]; then
    MAC=$(bluetoothctl devices 2>/dev/null | awk 'tolower($0) ~ /honor|huawei|phone/ {print $2; exit}')
fi
if [ -z "${MAC:-}" ]; then
    echo "$(date '+%F %T') 没有可监控的设备，退出" >>"$LOG"
    exit 1
fi
printf 'MAC=%s\n' "$MAC" > "$CONF"

log() { echo "$(date '+%F %T') $*" >>"$LOG"; }

notify() {
    command -v notify-send >/dev/null && notify-send "蓝牙看门狗" "$*" 2>/dev/null || true
}

connected() {
    bluetoothctl info "$MAC" 2>/dev/null | grep -q "Connected: yes"
}

paired() {
    bluetoothctl info "$MAC" 2>/dev/null | grep -q "Paired: yes"
}

LAST_RECOVER=0

recover() {
    local now
    now=$(date +%s)
    if [ $((now - LAST_RECOVER)) -lt 600 ]; then
        log "修复冷却中，跳过"
        return
    fi
    LAST_RECOVER=$now

    log "进入修复流程"
    notify "检测到配对异常，正在清理并等待手机确认。请在手机上打开蓝牙页面。"

    pkill -f "bt-agent.py" 2>/dev/null
    ( python3 "$ROOT/bin/bt-agent.py" >/dev/null 2>&1 & )

    bluetoothctl disconnect "$MAC" >/dev/null 2>&1
    bluetoothctl remove "$MAC" >/dev/null 2>&1
    bluetoothctl power off >/dev/null 2>&1
    sleep 2
    bluetoothctl power on >/dev/null 2>&1
    sleep 2
    bluetoothctl pairable on >/dev/null 2>&1
    bluetoothctl discoverable-timeout 0 >/dev/null 2>&1
    bluetoothctl discoverable on >/dev/null 2>&1

    # 最多等 5 分钟，手机一出现就配对
    timeout 300 "$ROOT/bin/bt-audio.sh" watch 300 >>"$LOG" 2>&1 || true

    if paired; then
        log "修复成功，已重新配对"
        notify "蓝牙已重新配对成功"
        bluetoothctl trust "$MAC" >/dev/null 2>&1
        "$ROOT/bin/bt-audio.sh" audio on >>"$LOG" 2>&1 || true
    else
        log "修复超时（手机未确认配对）"
        notify "自动修复超时：请在手机上打开蓝牙页并确认配对"
    fi
}

# 名字必须稳定：手机是按名字+地址认设备的，改名会让它误以为是新设备
fix_name() {
    local cur
    cur=$(bluetoothctl show 2>/dev/null | awk -F': ' '/Alias:/{print $2; exit}')
    if [ "$cur" != "fedora" ]; then
        bluetoothctl set-alias fedora >/dev/null 2>&1
        log "适配器名字从 $cur 恢复为 fedora"
    fi
}

fix_name
log "看门狗启动，监控 $MAC"
while true; do
    if connected; then
        fix_name
        sleep 60
        continue
    fi

    log "未连接，尝试重连"
    out=$(timeout 25 bluetoothctl connect "$MAC" 2>&1)
    echo "$out" >>"$LOG"

    # 先看错误：key-missing 时 ACL 会短暂显示 Connected: yes，
    # 不能只凭 connected() 就判定成功，否则会一直误报“重连成功”。
    case "$out" in
        *key-missing*|*Authentication*|*Page\ Timeout*|*not\ available*|*Failed\ to\ connect*)
            log "重连失败（配对异常），进入修复"
            recover
            sleep 30
            continue
            ;;
    esac

    sleep 2
    if connected; then
        log "重连成功"
        bluetoothctl trust "$MAC" >/dev/null 2>&1
        "$ROOT/bin/bt-audio.sh" audio on >>"$LOG" 2>&1 || true
        sleep 60
        continue
    fi

    log "普通失败，30 秒后重试"

    sleep 30
done
