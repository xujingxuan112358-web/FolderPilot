#!/bin/bash
cd "$(dirname "$0")" || exit 1
for py in /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /opt/homebrew/bin/python3 python3; do
  if "$py" -c 'import tkinter,sys;assert sys.version_info >= (3,10)' 2>/dev/null; then
    exec "$py" folderpilot.py
  fi
done
echo "请从 https://www.python.org/downloads/macos/ 安装带 Tk 的 Python 3.10 或更新版本。"
read -r
