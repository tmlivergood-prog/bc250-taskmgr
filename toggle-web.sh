#!/usr/bin/env bash
if pgrep -f "bc250-web.py" >/dev/null; then pkill -f "bc250-web.py"
else nohup python3 /home/bazzite/bc250-taskmgr/bc250-web.py >/dev/null 2>&1 & sleep 0.4; xdg-open "http://127.0.0.1:8765" >/dev/null 2>&1 & fi
