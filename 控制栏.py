#!/usr/bin/env python3
"""投屏快捷栏：亮屏 / 关屏 / 音量 / 录制 / 设置（分辨率、帧率、码率）。

由 bin/mirror.sh 拉起，自己负责启动与重启 scrcpy 会话，因此设置可以即时生效。
"""

import datetime
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
ADB = os.path.join(ROOT, "platform-tools", "adb")
SCRCPY = os.path.join(ROOT, "bin", "scrcpy")

CONFIG_DIR = os.path.expanduser("~/.config/手机投屏")
CONFIG_FILE = os.path.join(CONFIG_DIR, "settings.json")

DEFAULTS = {"max_size": 0, "max_fps": 60, "bit_rate": "8M",
            "audio_playback": True, "audio_route": "usb"}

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


class Bar(Gtk.Window):
    def __init__(self, parent_pid=None, serial=None, launch=False):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.serial = serial or pick_device()
        self.parent_pid = parent_pid
        self.launch = launch
        self.scrcpy = None
        self._updating = False
        self.rec_proc = None
        self.rec_path = None
        self.rec_start = 0.0
        self.rec_timeout = 0
        self.restarting = False
        self._bt_busy = False
        self.settings = load_settings()
        self.audio_on = bool(self.settings.get("audio_playback", True))
        self.audio_route = self.settings.get("audio_route", "usb")
        self._shot_busy = False
        self._vol_guard = False
        self._vol_timer = 0
        self._dim_proc = None
        self.extra = os.environ.get("SCRCPY_EXTRA", "").split()
        self.closing = False

        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_keep_above(True)
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        self.stick()
        self.set_title("投屏快捷栏")

        self._apply_css()

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        box.set_border_width(8)

        self.status = Gtk.Label()
        self.status.set_markup("<small>连接中…</small>")
        box.pack_start(self.status, False, False, 4)
        box.pack_start(self._sep(), False, False, 2)

        self.btn_power = self._button("关屏", self.on_power_toggle)
        self.btn_power.set_tooltip_text("亮屏 / 关屏")
        self.btn_lock = self._button("🔒", self.on_lock)
        self.btn_lock.set_tooltip_text("锁屏")
        box.pack_start(self.btn_power, False, False, 0)
        box.pack_start(self.btn_lock, False, False, 0)
        box.pack_start(self._sep(), False, False, 2)

        box.pack_start(Gtk.Label(label="音量"), False, False, 0)
        self.vol_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.vol_scale.set_draw_value(False)
        self.vol_scale.set_size_request(120, -1)
        self.vol_scale.set_valign(Gtk.Align.CENTER)
        self.vol_scale.set_tooltip_text("拖动调节电脑输出音量")
        self.vol_scale.connect("value-changed", self.on_vol_scale)
        self.vol_label = Gtk.Label(label="--%")
        self.vol_label.set_size_request(46, -1)
        box.pack_start(self.vol_scale, False, False, 0)
        box.pack_start(self.vol_label, False, False, 4)
        box.pack_start(self._sep(), False, False, 2)

        box.pack_start(Gtk.Label(label="声音"), False, False, 0)
        self.sw_audio = Gtk.Switch()
        self.sw_audio.set_valign(Gtk.Align.CENTER)
        self.sw_audio.set_active(self.audio_on)
        self.sw_audio.connect("state-set", self.on_audio_switch)
        box.pack_start(self.sw_audio, False, False, 2)

        self.btn_route = self._button("🔊 USB", self.toggle_route)
        box.pack_start(self.btn_route, False, False, 0)
        box.pack_start(self._sep(), False, False, 2)

        self.btn_rec = self._button("● 录制", self.toggle_recording)
        box.pack_start(self.btn_rec, False, False, 0)

        self.btn_shot = self._button("📷", self.take_screenshot)
        box.pack_start(self.btn_shot, False, False, 0)

        self.btn_set = self._button("⚙", self.open_settings)
        box.pack_start(self.btn_set, False, False, 2)

        close = Gtk.Button(label="✕")
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.connect("clicked", lambda *_: self.destroy())
        box.pack_start(close, False, False, 0)

        self.add(box)

        self.connect("button-press-event", self.on_drag)
        self.connect("destroy", self.on_destroy)
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            GLib.unix_signal_add(GLib.PRIORITY_HIGH, sig, self._on_signal)

        self.show_all()
        GLib.idle_add(self._place_top_right)
        self.refresh()
        GLib.timeout_add_seconds(3, self._tick)
        GLib.timeout_add_seconds(1, self._watch_scrcpy)


        if self.launch and self.serial:
            self._start_scrcpy()

    # ---------- 样式 ----------
    def _apply_css(self):
        css = b"""
        window { background-color: #1c1c1e; border-radius: 12px; }
        label { color: #e8e8ec; }
        button {
            background-image: none; background-color: #2c2c30;
            color: #e8e8ec; border: 1px solid #3a3a40;
            border-radius: 7px; padding: 3px 10px; min-height: 22px;
        }
        button:hover { background-color: #3a3a42; }
        button:active { background-color: #4a4a55; }
        button.recording { background-color: #b3261e; border-color: #b3261e; }
        switch { background-color: #3a3a40; border-radius: 12px; }
        """
        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    def _button(self, text, handler):
        b = Gtk.Button(label=text)
        b.connect("clicked", handler)
        return b

    def _sep(self):
        return Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)

    def _place_top_right(self, *_):
        w, _h = self.get_size()
        screen = Gdk.Screen.get_default()
        geo = screen.get_monitor_geometry(screen.get_primary_monitor())
        self.move(geo.x + geo.width - w - 12, geo.y + 8)
        return False

    # ---------- scrcpy 会话 ----------
    def _scrcpy_args(self, record_path=None):
        s = self.settings
        args = [SCRCPY, "-s", self.serial]
        if s.get("max_size"):
            args.append(f"--max-size={s['max_size']}")
        if s.get("max_fps"):
            args.append(f"--max-fps={s['max_fps']}")
        if s.get("bit_rate"):
            args.append(f"--video-bit-rate={s['bit_rate']}")
        if record_path:
            args += ["--no-window", "--no-playback", "--record", record_path]
        elif self.audio_route == "bt" and self._bt_connected():
            # 声音走蓝牙（A2DP），scrcpy 不再转发音频；录制会话不受影响
            args.append("--no-audio")
        elif not self.audio_on:
            args.append("--no-audio-playback")
        else:
            args += self.extra
        return args

    def _start_scrcpy(self):
        if self.closing or not self.serial:
            return False
        try:
            self.scrcpy = subprocess.Popen(
                self._scrcpy_args(), start_new_session=True,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except Exception:
            self.scrcpy = None
        self.restarting = False
        return False

    def _watch_scrcpy(self, *_):
        if self.closing or self.restarting:
            return True
        if self.launch and self.scrcpy and self.scrcpy.poll() is not None:
            # 投屏窗口被关掉 → 快捷栏一起退出
            self.destroy()
            return False
        return True

    # ---------- 设备状态 ----------
    def _tick(self, *_):
        if self.parent_pid and not self._parent_alive():
            self.destroy()
            return False
        if not self.serial:
            self.serial = pick_device()
        self.refresh()
        return True

    def _parent_alive(self):
        try:
            os.kill(self.parent_pid, 0)
            return True
        except Exception:
            return False

    def screen_awake(self):
        out = adb(self.serial, "shell", "dumpsys", "power")
        m = re.search(r"mWakefulness=(\w+)", out)
        if not m:
            return None
        return m.group(1) in ("Awake", "Dreaming")

    def volume(self):
        out = adb(self.serial, "shell", "cmd", "media_session", "volume", "--stream", "3", "--get")
        m = re.search(r"volume is (\d+) in range \[(\d+)\.\.(\d+)\]", out)
        if not m:
            return None, None
        return int(m.group(1)), int(m.group(3))

    def refresh(self):
        if not self.serial:
            self.status.set_markup("<small>未连接设备</small>")
            return
        awake = self.screen_awake()
        vol, vmax = self.volume()
        self._updating = True
        disp = self.display_on()
        self.btn_power.set_label("亮屏" if self._dim_active() else "关屏")
        self._sync_volume()
        self._updating = False
        short = self.serial[-6:] if len(self.serial) > 8 else self.serial
        self.status.set_markup(f"<small>● {short}</small>")
        self._refresh_route_label()

    # ---------- 交互 ----------
    def on_drag(self, _w, e):
        if e.button == 1:
            self.begin_move_drag(e.button, int(e.x_root), int(e.y_root), e.time)
        return False

    def _dim_active(self):
        return self._dim_proc is not None and self._dim_proc.poll() is None

    def display_on(self):
        return not self._dim_active()

    def on_power_toggle(self, *_):
        """只开关手机显示屏：用一条隐藏的 scrcpy 会话保持 --turn-screen-off，
        设备本身保持唤醒、不锁屏；结束该会话即恢复亮屏。"""
        if not self.serial:
            return
        if self._dim_active():
            try:
                os.killpg(os.getpgid(self._dim_proc.pid), signal.SIGINT)
            except Exception:
                try:
                    self._dim_proc.terminate()
                except Exception:
                    pass
            self._dim_proc = None
        else:
            try:
                self._dim_proc = subprocess.Popen(
                    [os.path.join(ROOT, "bin", "scrcpy"), "-s", self.serial,
                     "--no-window", "--no-playback", "--no-audio",
                     "--turn-screen-off", "--max-fps=5"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True)
            except Exception:
                self._dim_proc = None
        GLib.timeout_add(1500, lambda: (self.refresh(), False)[1])

    def on_lock(self, *_):
        """锁屏：直接按电源键，熄灭并上锁。"""
        if not self.serial:
            return
        adb(self.serial, "shell", "input", "keyevent", "26")
        GLib.timeout_add(1200, lambda: (self.refresh(), False)[1])

    # ---------- 音量（电脑输出，拖动条）----------
    def _pc_volume(self):
        try:
            out = subprocess.run(["pactl", "get-sink-volume", "@DEFAULT_SINK@"],
                                 capture_output=True, text=True, timeout=4).stdout
        except Exception:
            return None
        m = re.search(r"(\d+)%", out)
        return int(m.group(1)) if m else None

    def _sync_volume(self):
        pct = self._pc_volume()
        if pct is None:
            self.vol_label.set_text("--%")
            return
        self.vol_label.set_text(f"{pct}%")
        if abs(self.vol_scale.get_value() - pct) >= 1:
            self._vol_guard = True
            self.vol_scale.set_value(pct)
            self._vol_guard = False

    def on_vol_scale(self, scale):
        if self._vol_guard:
            return
        pct = int(round(scale.get_value()))
        self.vol_label.set_text(f"{pct}%")
        if self._vol_timer:
            GLib.source_remove(self._vol_timer)
        # 拖动时防抖，松手/停顿 80ms 才真正下发
        self._vol_timer = GLib.timeout_add(80, self._apply_volume, pct)

    def _apply_volume(self, pct):
        self._vol_timer = 0
        self._dim_proc = None
        try:
            subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{pct}%"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4)
        except Exception:
            pass
        return False

    # ---------- 录制 ----------
    def toggle_recording(self, *_):
        if self.rec_proc:
            self.stop_recording()
        else:
            self.start_recording()

    def start_recording(self):
        if not self.serial or self.rec_proc:
            return
        out_dir = os.path.expanduser("~/Videos/手机录制")
        os.makedirs(out_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self.rec_path = os.path.join(out_dir, f"{stamp}.mkv")
        try:
            self.rec_proc = subprocess.Popen(
                self._scrcpy_args(self.rec_path), start_new_session=True,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except Exception:
            self.rec_proc = None
            return
        self.rec_start = time.monotonic()
        self.btn_rec.get_style_context().add_class("recording")
        self.btn_rec.set_label("● REC 00:00")
        if self.rec_timeout:
            try:
                GLib.source_remove(self.rec_timeout)
            except Exception:
                pass
        self.rec_timeout = GLib.timeout_add(1000, self._rec_tick)

    def _rec_tick(self):
        if not self.rec_proc:
            return False
        if self.rec_proc.poll() is not None:
            self.rec_proc = None
            self._set_rec_idle()
            return False
        secs = int(time.monotonic() - self.rec_start)
        dot = "●" if secs % 2 == 0 else "○"
        self.btn_rec.set_label(f"{dot} REC {secs // 60:02d}:{secs % 60:02d}")
        return True

    def _cancel_rec_timer(self):
        if self.rec_timeout:
            try:
                GLib.source_remove(self.rec_timeout)
            except Exception:
                pass
            self.rec_timeout = 0

    def _finish_recording_now(self, proc):
        """在后台线程里把子进程收尾，绝不阻塞界面。"""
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

    def stop_recording(self, quiet=False):
        proc, path = self.rec_proc, self.rec_path
        if not proc:
            return
        self.rec_proc = None
        self._cancel_rec_timer()
        self.btn_rec.set_sensitive(False)
        self.btn_rec.set_label("停止中…")

        def worker():
            self._finish_recording_now(proc)
            GLib.idle_add(self._rec_done, path, quiet)

        threading.Thread(target=worker, daemon=True).start()

    def _rec_done(self, path, quiet):
        self._set_rec_idle()
        self.btn_rec.set_sensitive(True)
        if not quiet and path and os.path.exists(path) and os.path.getsize(path) > 0:
            try:
                subprocess.Popen(["notify-send", "录制已保存", path],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
        return False

    def _set_rec_idle(self):
        self.btn_rec.get_style_context().remove_class("recording")
        self.btn_rec.set_label("● 录制")

    def stop_recording_blocking(self):
        proc = self.rec_proc
        if not proc:
            return
        self.rec_proc = None
        self._cancel_rec_timer()
        self._finish_recording_now(proc)
        self._set_rec_idle()

    # ---------- 声音路由：USB 转发 / 蓝牙 A2DP ----------
    def _bt_connected(self):
        try:
            out = subprocess.run(["bluetoothctl", "devices", "Connected"],
                                 capture_output=True, text=True, timeout=4).stdout
            return "Device" in out
        except Exception:
            return False

    def _bt_sink_name(self):
        try:
            out = subprocess.run(["pactl", "list", "short", "sinks"],
                                 capture_output=True, text=True, timeout=4).stdout
        except Exception:
            return ""
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 2 and "bluez" in parts[1]:
                return parts[1]
        return ""

    def _refresh_route_label(self):
        if self.audio_route == "bt":
            dot = "●" if self._bt_connected() else "○"
            self.btn_route.set_label(f"🔊 蓝牙{dot}")
        else:
            self.btn_route.set_label("🔊 USB")

    def toggle_route(self, *_):
        self.audio_route = "bt" if self.audio_route == "usb" else "usb"
        self.settings["audio_route"] = self.audio_route
        save_settings(self.settings)
        self._refresh_route_label()
        if self.audio_route == "bt":
            threading.Thread(target=self._bt_setup, daemon=True).start()
            try:
                subprocess.Popen(
                    ["notify-send", "声音改走蓝牙",
                     "电脑已进入可被发现（fedora）；请在手机蓝牙里配对/连接一次"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
        else:
            try:
                subprocess.run([os.path.join(ROOT, "bin", "bt-audio.sh"), "audio", "off"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
                subprocess.run([os.path.join(ROOT, "bin", "bt-audio.sh"), "off"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
            except Exception:
                pass
        self._restart_session()

    def _bt_setup(self):
        script = os.path.join(ROOT, "bin", "bt-audio.sh")
        try:
            subprocess.run([script, "on"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=30)
        except Exception:
            pass
        try:
            subprocess.run([script, "audio", "on"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=15)
        except Exception:
            pass
        GLib.idle_add(self._refresh_route_label)

    # ---------- 本机声音开关（不影响录制）----------
    def on_audio_switch(self, _sw, state):
        self.audio_on = bool(state)
        self.settings["audio_playback"] = self.audio_on
        save_settings(self.settings)
        if self.audio_route == "bt":
            try:
                subprocess.run(["pactl", "set-sink-mute", "@DEFAULT_SINK@",
                                "0" if self.audio_on else "1"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=4)
            except Exception:
                pass
            return False
        self._restart_session()
        return False

    # ---------- 截图并复制 ----------
    def take_screenshot(self, *_):
        if not self.serial:
            return
        if self._shot_busy:
            return
        self._shot_busy = True
        out_dir = os.path.expanduser("~/Pictures/手机截图")
        os.makedirs(out_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        path = os.path.join(out_dir, f"{stamp}.png")
        self.btn_shot.set_sensitive(False)
        self.btn_shot.set_label("截图中…")
        threading.Thread(target=self._shot_worker, args=(path,), daemon=True).start()

    def _shot_worker(self, path):
        ok, copied = False, False
        try:
            ok = self._capture_fast(path)
        except Exception:
            ok = False
        if not ok:
            # 兜底：旧路径（手机端直接出 PNG，慢但兼容）
            ok = False
            try:
                with open(path, "wb") as f:
                    r = subprocess.run(
                        [ADB, "-s", self.serial, "exec-out", "screencap", "-p"],
                        stdout=f, stderr=subprocess.DEVNULL, timeout=20)
                ok = r.returncode == 0 and os.path.getsize(path) > 0
            except Exception:
                ok = False
        copied = self._copy_image(path) if ok else False
        GLib.idle_add(self._shot_done, path, ok, copied)

    def _shot_serial(self):
        """截图优先走 USB（比无线快一个数量级），没有再用当前会话设备。"""
        try:
            out = subprocess.run([ADB, "devices"], capture_output=True, text=True, timeout=4).stdout
            for line in out.splitlines()[1:]:
                parts = line.split()
                if len(parts) >= 2 and parts[1] == "device" and ":" not in parts[0]:
                    return parts[0]
        except Exception:
            pass
        return self.serial

    def _capture_fast(self, path):
        """手机端出 raw（~0.33s）+ pull（~0.5s）+ 本地编码（~0.12s），比 screencap -p 快一倍。"""
        from PIL import Image
        serial = self._shot_serial()
        remote = "/data/local/tmp/_shot.raw"
        local = path + ".raw"
        r = subprocess.run([ADB, "-s", serial, "shell", f"screencap {remote}"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        if r.returncode != 0:
            return False
        try:
            subprocess.run([ADB, "-s", serial, "pull", remote, local],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        finally:
            subprocess.run([ADB, "-s", serial, "shell", f"rm -f {remote}"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        if not os.path.exists(local) or os.path.getsize(local) < 64:
            return False
        with open(local, "rb") as f:
            data = f.read()
        os.remove(local)
        # 头部：Android 12 是 16 字节（w,h,format,colorspace），旧版 12 字节
        w, h = int.from_bytes(data[0:4], "little"), int.from_bytes(data[4:8], "little")
        if len(data) == w * h * 4 + 16:
            body = data[16:]
        elif len(data) == w * h * 4 + 12:
            body = data[12:]
        else:
            return False
        img = Image.frombytes("RGBA", (w, h), body)
        img.save(path, compress_level=3)
        return os.path.getsize(path) > 0

    def _copy_image(self, path):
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
        try:
            from gi.repository import GdkPixbuf
            pb = GdkPixbuf.Pixbuf.new_from_file(path)
            cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            cb.set_image(pb)
            cb.store()
            return True
        except Exception:
            return False

    def _shot_done(self, path, ok, copied):
        self._shot_busy = False
        self._vol_guard = False
        self._vol_timer = 0
        self._dim_proc = None
        self.btn_shot.set_sensitive(True)
        self.btn_shot.set_label("✓ 已复制" if copied else ("✓ 已截图" if ok else "截图失败"))
        title = "截图已复制到剪贴板" if copied else "截图已保存"
        if ok:
            try:
                subprocess.Popen(["notify-send", title, path],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
        GLib.timeout_add(1600, self._shot_reset)
        return False

    def _shot_reset(self):
        self.btn_shot.set_label("📷")
        return False

    # ---------- 设置 ----------
    def open_settings(self, *_):
        win = Gtk.Window(title="设置")
        win.set_default_size(320, -1)
        win.set_resizable(False)
        win.set_modal(True)
        win.set_transient_for(self)

        grid = Gtk.Grid(row_spacing=10, column_spacing=14)
        grid.set_border_width(16)

        grid.attach(Gtk.Label(label="分辨率"), 0, 0, 1, 1)
        self.cb_size = self._combo(SIZES, self.settings.get("max_size", 0))
        grid.attach(self.cb_size, 1, 0, 1, 1)

        grid.attach(Gtk.Label(label="帧率"), 0, 1, 1, 1)
        self.cb_fps = self._combo(FPS, self.settings.get("max_fps", 60))
        grid.attach(self.cb_fps, 1, 1, 1, 1)

        grid.attach(Gtk.Label(label="码率"), 0, 2, 1, 1)
        self.cb_rate = self._combo(BITRATES, self.settings.get("bit_rate", "8M"))
        grid.attach(self.cb_rate, 1, 2, 1, 1)

        hint = Gtk.Label()
        hint.set_markup("<small>改完点「应用」，投屏会自动重连</small>")
        grid.attach(hint, 0, 3, 2, 1)

        btns = Gtk.Box(spacing=8)
        btns.set_homogeneous(True)
        cancel = Gtk.Button(label="取消")
        apply = Gtk.Button(label="应用")
        cancel.connect("clicked", lambda *_: win.destroy())
        apply.connect("clicked", lambda *_: (self._apply_settings(), win.destroy()))
        btns.pack_start(cancel, True, True, 0)
        btns.pack_start(apply, True, True, 0)
        grid.attach(btns, 0, 4, 2, 1)

        win.add(grid)
        win.show_all()
        self._settings_win = win

    def _combo(self, items, current):
        cb = Gtk.ComboBoxText()
        for label, value in items:
            cb.append(str(value), label)
        cb.set_active_id(str(current))
        if cb.get_active_id() is None:
            cb.set_active(0)
        return cb

    def _apply_settings(self):
        def as_int(cb, default):
            try:
                return int(cb.get_active_id())
            except Exception:
                return default

        self.settings["max_size"] = as_int(self.cb_size, 0)
        self.settings["max_fps"] = as_int(self.cb_fps, 60)
        self.settings["bit_rate"] = self.cb_rate.get_active_id() or "8M"
        save_settings(self.settings)
        self._restart_session()

    def _restart_session(self):
        if self.rec_proc:
            self.stop_recording_blocking()
        if not self.launch:
            self._start_scrcpy()
            return
        self.status.set_markup("<small>重连中…</small>")
        self.restarting = True
        old = self.scrcpy
        self.scrcpy = None

        def worker():
            if old and old.poll() is None:
                try:
                    os.killpg(os.getpgid(old.pid), signal.SIGINT)
                except Exception:
                    pass
                try:
                    old.wait(timeout=6)
                except Exception:
                    try:
                        os.killpg(os.getpgid(old.pid), signal.SIGKILL)
                    except Exception:
                        pass
            GLib.idle_add(self._start_scrcpy)
            GLib.idle_add(lambda: (self.refresh(), False)[1])

        threading.Thread(target=worker, daemon=True).start()

    def _on_signal(self, *_):
        self.destroy()
        return False

    # ---------- 退出 ----------
    def on_destroy(self, *_):
        self.closing = True
        if self._dim_active():
            try:
                os.killpg(os.getpgid(self._dim_proc.pid), signal.SIGINT)
            except Exception:
                pass
        self.stop_recording_blocking()
        if self.scrcpy and self.scrcpy.poll() is None:
            try:
                os.killpg(os.getpgid(self.scrcpy.pid), signal.SIGINT)
            except Exception:
                pass
        Gtk.main_quit()


def main():
    if not os.path.exists(ADB):
        sys.stderr.write(f"找不到 adb: {ADB}\n")
        return 1
    parent = None
    serial = None
    launch = False
    argv = sys.argv[1:]
    for i, a in enumerate(argv):
        if a == "--parent-pid" and i + 1 < len(argv):
            parent = int(argv[i + 1])
        elif a == "--serial" and i + 1 < len(argv):
            serial = argv[i + 1]
        elif a == "--launch":
            launch = True
    Bar(parent, serial, launch)
    Gtk.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
