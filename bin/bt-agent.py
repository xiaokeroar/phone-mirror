#!/usr/bin/env python3
"""自动确认的 BlueZ 配对代理（NoInputNoOutput / Just Works）。

Bluetoothctl 自带的代理会交互式问 "Confirm passkey (yes/no)"，脚本里没人回答就
AuthenticationTimeout。这里注册一个不提问的代理，配对请求直接放行。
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
    <method name="RequestPinCode">
      <arg type="o" direction="in"/><arg type="s" direction="out"/>
    </method>
    <method name="DisplayPinCode">
      <arg type="o" direction="in"/><arg type="s" direction="in"/>
    </method>
    <method name="RequestPasskey">
      <arg type="o" direction="in"/><arg type="u" direction="out"/>
    </method>
    <method name="DisplayPasskey">
      <arg type="o" direction="in"/><arg type="u" direction="in"/><arg type="q" direction="in"/>
    </method>
    <method name="RequestConfirmation">
      <arg type="o" direction="in"/><arg type="u" direction="in"/>
    </method>
    <method name="RequestAuthorization">
      <arg type="o" direction="in"/>
    </method>
    <method name="AuthorizeService">
      <arg type="o" direction="in"/><arg type="s" direction="in"/>
    </method>
    <method name="Cancel"/>
  </interface>
</node>
"""


def log(msg):
    print(msg, flush=True)


def on_call(conn, sender, path, iface, method, params, invocation):
    if method == "RequestConfirmation":
        log(f"自动确认配对（passkey {params.unpack()[1]}）")
    elif method in ("RequestAuthorization", "AuthorizeService"):
        log(f"自动授权: {method}")
    elif method in ("RequestPinCode", "RequestPasskey"):
        log(f"{method} -> 放行")
    invocation.return_value(None if method != "RequestPinCode" else GLib.Variant("(s)", ("0000",)))


def main():
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    node = Gio.DBusNodeInfo.new_for_xml(AGENT_XML)
    bus.register_object(AGENT_PATH, node.interfaces[0], on_call, None, None)

    cap = sys.argv[1] if len(sys.argv) > 1 else "NoInputNoOutput"
    try:
        bus.call_sync(
            "org.bluez", "/org/bluez", "org.bluez.AgentManager1", "RegisterAgent",
            GLib.Variant("(os)", (AGENT_PATH, cap)),
            None, Gio.DBusCallFlags.NONE, -1, None,
        )
        log(f"配对代理已注册（capability={cap}），等待配对请求…")
    except GLib.Error as exc:
        log(f"注册失败: {exc}")
        return 1

    try:
        bus.call_sync(
            "org.bluez", "/org/bluez", "org.bluez.AgentManager1", "RequestDefaultAgent",
            GLib.Variant("(o)", (AGENT_PATH,)),
            None, Gio.DBusCallFlags.NONE, -1, None,
        )
        log("已设为默认代理")
    except GLib.Error as exc:
        log(f"设置默认代理失败（可能已有别的代理）: {exc}")

    GLib.MainLoop().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
