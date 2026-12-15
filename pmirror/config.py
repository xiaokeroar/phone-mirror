"""配置读写与可选项定义。"""
import json
import os

CONFIG_DIR = os.path.expanduser("~/.config/手机投屏")
CONFIG_FILE = os.path.join(CONFIG_DIR, "settings.json")

DEFAULTS = {
    "max_size": 0,
    "max_fps": 60,
    "bit_rate": "8M",
    "audio_playback": True,
    "audio_route": "usb",
    "brightness_step": 25,
}

SIZES = [("原生分辨率", 0), ("1920", 1920), ("1600", 1600),
         ("1280", 1280), ("1024", 1024), ("800", 800)]
FPS = [("60", 60), ("30", 30), ("24", 24)]
BITRATES = [("2 Mbps", "2M"), ("4 Mbps", "4M"), ("8 Mbps", "8M"),
            ("12 Mbps", "12M"), ("16 Mbps", "16M"), ("24 Mbps", "24M")]


def load_settings():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            data = json.load(f)
        for k in DEFAULTS:
            if k in data:
                cfg[k] = data[k]
    except Exception:
        pass
    return cfg


def save_settings(cfg):
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
