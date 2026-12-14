#!/usr/bin/env bash
# 把两个启动图标装到应用菜单（不需要 root）
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$HOME/.local/share/applications"
cp "$DIR/手机投屏.desktop" "$DIR/QtScrcpy.desktop" "$HOME/.local/share/applications/"
chmod +x "$DIR/QtScrcpy.AppImage" "$DIR/bin/mirror.sh" "$DIR/bin/scrcpy" 2>/dev/null || true
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
echo "完成：在「显示应用程序」里搜 手机投屏 / QtScrcpy"
