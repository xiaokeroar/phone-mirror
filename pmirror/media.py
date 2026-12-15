"""截图与录像的底层动作（子进程、raw 抓取、本地编码）。"""
import os
import signal
import subprocess

from . import adbctl


def shot_dir():
    path = os.path.expanduser("~/Pictures/手机截图")
    os.makedirs(path, exist_ok=True)
    return path


def capture_fast(serial, path):
    """手机端出 raw → adb pull → Pillow 本地编码，比 screencap -p 快约一倍。"""
    from PIL import Image
    remote = "/data/local/tmp/_shot.raw"
    local = path + ".raw"
    ok, _ = adbctl.run(serial, "shell", f"screencap {remote}", timeout=15)
    if not ok:
        return False
    try:
        adbctl.run(serial, "pull", remote, local, timeout=30)
    finally:
        adbctl.run(serial, "shell", f"rm -f {remote}", timeout=10)
    if not os.path.exists(local) or os.path.getsize(local) < 64:
        return False
    with open(local, "rb") as f:
        data = f.read()
    os.remove(local)
    w = int.from_bytes(data[0:4], "little")
    h = int.from_bytes(data[4:8], "little")
    if len(data) == w * h * 4 + 16:
        body = data[16:]
    elif len(data) == w * h * 4 + 12:
        body = data[12:]
    else:
        return False
    img = Image.frombytes("RGBA", (w, h), body)
    img.save(path, compress_level=3)
    return os.path.getsize(path) > 0


def capture_png(serial, path):
    """兜底：手机端直接出 PNG。"""
    try:
        with open(path, "wb") as f:
            r = subprocess.run(
                [adbctl.ADB, "-s", serial, "exec-out", "screencap", "-p"],
                stdout=f, stderr=subprocess.DEVNULL, timeout=20)
        return r.returncode == 0 and os.path.getsize(path) > 0
    except Exception:
        return False


def finish_process(proc):
    """SIGINT 让子进程正常收尾，超时才 SIGKILL。"""
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGINT)
    except Exception:
        try:
            proc.terminate()
        except Exception:
            pass
    try:
        proc.wait(timeout=6)
    except Exception:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            pass
