#!/usr/bin/env bash
if pgrep -f "bc250-gui.py" >/dev/null; then
  pkill -f "bc250-gui.py"
else
  nohup python3 /home/bazzite/bc250-taskmgr/bc250-gui.py >/dev/null 2>&1 &
fi
