#!/usr/bin/env bash
# 把「手机投屏」启动图标装进应用菜单（不需要 root）
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
DESK="$HOME/.local/share/applications/手机投屏.desktop"

mkdir -p "$HOME/.local/share/applications"
sed "s|/path/to/phone-mirror|$DIR|g" "$DIR/手机投屏.desktop.example" > "$DESK"
chmod +x "$DIR/控制栏.py" "$DIR/bin/"*.sh 2>/dev/null || true
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
echo "完成：在「显示应用程序」里搜「手机投屏」"
