#!/usr/bin/env bash
set -e
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="$HOME/bc250-taskmgr"
mkdir -p "$TARGET" "$HOME/.local/bin" "$HOME/.local/share/applications"
[ "$DIR" != "$TARGET" ] && cp -f "$DIR"/*.py "$DIR"/*.sh "$TARGET/"
chmod +x "$TARGET"/*.py "$TARGET"/*.sh
ln -sf "$TARGET/bc250-gui.py" "$HOME/.local/bin/bc250-gui.py"
ln -sf "$TARGET/bc250-web.py" "$HOME/.local/bin/bc250-web.py"
cat > "$HOME/.local/share/applications/bc250-taskmgr-gui.desktop" <<EOF
[Desktop Entry]
Name=BC-250 Task Manager
Exec=$TARGET/toggle-taskmgr.sh
Icon=utilities-system-monitor
Type=Application
Categories=System;Monitor;
EOF
cat > "$HOME/.local/share/applications/bc250-taskmgr-web.desktop" <<EOF
[Desktop Entry]
Name=BC-250 Web Monitor
Exec=$TARGET/toggle-web.sh
Icon=network-workgroup
Type=Application
Categories=System;Monitor;
EOF
python3 -c "import psutil" 2>/dev/null || pip install --user psutil
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
echo "Installed BC-250 Task Manager Suite!"
