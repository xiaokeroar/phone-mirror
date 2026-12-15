"""scrcpy 会话参数构建。"""
from . import adbctl


def build_args(serial, settings, *, audio_route="usb", audio_on=True,
               bt_connected=False, extra=None, record_path=None):
    args = [adbctl.SCRCPY, "-s", serial]
    if settings.get("max_size"):
        args.append(f"--max-size={settings['max_size']}")
    if settings.get("max_fps"):
        args.append(f"--max-fps={settings['max_fps']}")
    if settings.get("bit_rate"):
        args.append(f"--video-bit-rate={settings['bit_rate']}")
    if record_path:
        args += ["--no-window", "--no-playback", "--record", record_path]
    elif audio_route == "bt" and bt_connected:
        # 声音走蓝牙 A2DP 时，scrcpy 不再转发音频（录制会话不受影响）
        args.append("--no-audio")
    elif not audio_on:
        args.append("--no-audio-playback")
    else:
        args += list(extra or [])
    return args
