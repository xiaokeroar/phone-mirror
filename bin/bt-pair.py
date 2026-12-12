#!/usr/bin/env python3
"""用 D-Bus 直接配对：自带 NoInputNoOutput 代理，不再经过 bluetoothctl 的交互式确认。

用法: python3 bin/bt-pair.py AA:BB:CC:DD:EE:FF
"""

import sys

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

AGENT_PATH = "/org/xkh/btagent"
AGENT_XML = """
<node>
  <interface name="org.bluez.Agent1">
    <method name="Release"/>
    <method name="RequestPinCode"><arg type="o" direction="in"/><arg type="s" direction="out"/></method>
    <method name="DisplayPinCode"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
    <method name="RequestPasskey"><arg type="o" direction="in"/><arg type="u" direction="out"/></method>
    <method name="DisplayPasskey"><arg type="o" direction="in"/><arg type="u" direction="in"/><arg type="q" direction="in"/></method>
    <method name="RequestConfirmation"><arg type="o" direction="in"/><arg type="u" direction="in"/></method>
    <method name="RequestAuthorization"><arg type="o" direction="in"/></method>
    <method name="AuthorizeService"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
    <method name="Cancel"/>
  </interface>
</node>
"""


def log(msg):
    print(msg, flush=True)


def make_agent(bus):
    node = Gio.DBusNodeInfo.new_for_xml(AGENT_XML)

    def on_call(conn, sender, path, iface, method, params, invocation):
        log(f"  [代理] {method} -> 自动放行")
        if method == "RequestPinCode":
            invocation.return_value(GLib.Variant("(s)", ("")))
        else:
            invocation.return_value(None)

    bus.register_object(AGENT_PATH, node.interfaces[0], on_call, None, None)
    try:
        bus.call_sync("org.bluez", "/org/bluez", "org.bluez.AgentManager1",
                      "RegisterAgent", GLib.Variant("(os)", (AGENT_PATH, "NoInputNoOutput")),
                      None, Gio.DBusCallFlags.NONE, -1, None)
        bus.call_sync("org.bluez", "/org/bluez", "org.bluez.AgentManager1",
                      "RequestDefaultAgent", GLib.Variant("(o)", (AGENT_PATH,)),
                      None, Gio.DBusCallFlags.NONE, -1, None)
        log("代理已注册并设为默认（NoInputNoOutput）")
    except GLib.Error as exc:
        log(f"代注册失败: {exc.message}")


def prop(bus, path, iface, name):
    try:
        v = bus.call_sync("org.bluez", path, "org.freedesktop.DBus.Properties", "Get",
                          GLib.Variant("(ss)", (iface, name)), None,
                          Gio.DBusCallFlags.NONE, -1, None)
        return v.unpack()[0]
    except GLib.Error:
        return None


def call(bus, path, iface, method, timeout=60000):
    try:
        bus.call_sync("org.bluez", path, iface, method, None, None,
                      Gio.DBusCallFlags.NONE, timeout, None)
        return True, ""
    except GLib.Error as exc:
        return False, exc.message


def main():
    mac = sys.argv[1] if len(sys.argv) > 1 else ""
    if ":" not in mac:
        log("用法: bt-pair.py <MAC>")
        return 1
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    make_agent(bus)

    dev = "/org/bluez/hci0/dev_" + mac.replace(":", "_").upper()
    if prop(bus, dev, "org.bluez.Device1", "Address") is None:
        log("设备对象不存在，先扫描 10 秒…")
        call(bus, "/org/bluez/hci0", "org.bluez.Adapter1", "StartDiscovery")
        GLib.timeout_add_seconds(10, lambda: False)
        ctx = GLib.MainContext.default()
        end = GLib.get_monotonic_time() + 10_000_000
        while GLib.get_monotonic_time() < end:
            ctx.iteration(False)
            GLib.usleep(100_000)
        call(bus, "/org/bluez/hci0", "org.bluez.Adapter1", "StopDiscovery")

    if prop(bus, dev, "org.bluez.Device1", "Address") is None:
        log("设备仍不存在（手机没在可被发现状态？）")
        return 1

    log(f"开始配对 {mac} …")
    ok, err = call(bus, dev, "org.bluez.Device1", "Pair")
    log(f"Pair: {'成功' if ok else '失败 - ' + err}")

    if not ok and "AlreadyExists" not in err:
        return 1

    ok2, err2 = call(bus, dev, "org.bluez.Device1", "Connect", timeout=30000)
    log(f"Connect: {'成功' if ok2 else '失败 - ' + err2}")

    for name in ("Paired", "Bonded", "Connected", "Trusted"):
        log(f"{name} = {prop(bus, dev, 'org.bluez.Device1', name)}")
    log("=== 音频节点 ===")
    try:
        import subprocess
        out = subprocess.run(["pactl", "list", "short", "sinks"], capture_output=True, text=True).stdout
        bluez = [l for l in out.splitlines() if "bluez" in l]
        log("\n".join(bluez) if bluez else "无 bluez sink")
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
