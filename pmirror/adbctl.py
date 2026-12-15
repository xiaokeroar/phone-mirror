"""adb 调用与设备操作（屏幕、按键、旋转、亮度、安装、推送、输入）。"""
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADB = os.path.join(ROOT, "platform-tools", "adb")
SCRCPY = os.path.join(ROOT, "bin", "scrcpy")


def adb(serial, *args, timeout=8):
    cmd = [ADB]
    if serial:
        cmd += ["-s", serial]
    cmd += list(args)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.stdout
    except Exception:
        return ""


def run(serial, *args, timeout=60):
    """返回 (成功, 输出)。"""
    cmd = [ADB]
    if serial:
        cmd += ["-s", serial]
    cmd += list(args)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, (r.stdout + r.stderr).strip()
    except Exception as exc:
        return False, str(exc)


def pick_device():
    out = adb(None, "devices")
    usb = tcp = None
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            if ":" in parts[0]:
                tcp = tcp or parts[0]
            else:
                usb = usb or parts[0]
    return usb or tcp


def screen_awake(serial):
    out = adb(serial, "shell", "dumpsys", "power")
    m = re.search(r"mWakefulness=(\w+)", out)
    if not m:
        return None
    return m.group(1) in ("Awake", "Dreaming")


def display_on(serial):
    out = adb(serial, "shell", "dumpsys", "display")
    m = re.search(r"Display State=(\w+)", out)
    return None if not m else m.group(1).upper() == "ON"


def media_volume(serial):
    out = adb(serial, "shell", "cmd", "media_session", "volume", "--stream", "3", "--get")
    m = re.search(r"volume is (\d+) in range \[(\d+)\.\.(\d+)\]", out)
    if not m:
        return None, None
    return int(m.group(1)), int(m.group(3))


def key(serial, code):
    """发送一个 input keyevent。"""
    adb(serial, "shell", "input", "keyevent", str(code))


def rotate_next(serial):
    """关闭自动旋转并轮转 0/90/180/270，返回新角度。"""
    out = adb(serial, "shell", "settings", "get", "system", "user_rotation")
    try:
        cur = int(out.strip())
    except ValueError:
        cur = 0
    nxt = (cur + 1) % 4
    adb(serial, "shell", "settings", "put", "system", "accelerometer_rotation", "0")
    adb(serial, "shell", "settings", "put", "system", "user_rotation", str(nxt))
    return nxt * 90


def brightness_step(serial, delta, step=25):
    """亮度加减（0-255），返回新亮度或 None。"""
    out = adb(serial, "shell", "settings", "get", "system", "screen_brightness")
    try:
        cur = int(out.strip())
    except ValueError:
        cur = 128
    new = max(0, min(255, cur + delta * step))
    adb(serial, "shell", "settings", "put", "system", "screen_brightness", str(new))
    return new


def install_apk(serial, path):
    return run(serial, "install", "-r", path, timeout=180)


def push_file(serial, path, target="/sdcard/Download/"):
    return run(serial, "push", path, target, timeout=600)


def input_text(serial, text):
    # adb input text 不接受空格，用 %s 代替
    safe = text.replace(" ", "%s")
    if not safe.isascii():
        # 非 ASCII 需要走剪贴板，这里先拒绝，由调用方提示
        return False, "仅支持 ASCII 文本（adb input text 限制）"
    adb(serial, "shell", "input", "text", safe)
    return True, ""
