"""电脑侧音频：默认输出的音量、蓝牙连接状态、图片写入剪贴板。"""
import re
import subprocess


def _run(*cmd, timeout=4, text=True):
    try:
        return subprocess.run(cmd, capture_output=True, text=text, timeout=timeout)
    except Exception:
        return None


def pc_volume():
    r = _run("pactl", "get-sink-volume", "@DEFAULT_SINK@")
    if not r:
        return None
    m = re.search(r"(\d+)%", r.stdout or "")
    return int(m.group(1)) if m else None


def set_pc_volume(pct):
    _run("pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{int(pct)}%")


def bt_connected():
    r = _run("bluetoothctl", "devices", "Connected")
    return bool(r and "Device" in (r.stdout or ""))


def bt_sink_name():
    r = _run("pactl", "list", "short", "sinks")
    if not r:
        return ""
    for line in (r.stdout or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and "bluez" in parts[1]:
            return parts[1]
    return ""


def copy_image(path):
    """把 PNG 写进剪贴板：wl-copy → xclip 依次尝试。"""
    for cmd in (["wl-copy", "--type", "image/png"],
                ["xclip", "-selection", "clipboard", "-t", "image/png"]):
        try:
            with open(path, "rb") as f:
                r = subprocess.run(cmd, stdin=f, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, timeout=10)
            if r.returncode == 0:
                return True
        except Exception:
            continue
    return False
