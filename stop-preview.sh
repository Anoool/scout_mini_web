#!/usr/bin/env bash
# Stop only the console and simulation launched by this project's preview.
set -eu
cd "$(dirname "$0")"
for name in web sim; do
  test -s "output/$name.pid" || continue
  pid=$(cat "output/$name.pid")
  [[ $pid =~ ^[1-9][0-9]*$ && -r /proc/$pid/cmdline ]] || continue
  cmd=$(tr '\0' ' ' < "/proc/$pid/cmdline")
  dir=$(readlink "/proc/$pid/cwd") || continue
  if [[ $name == web && $dir == "$PWD" && $cmd == *"import server; server.start()"* ]]; then
    kill -TERM "$pid"
  elif [[ $name == sim && $dir == "$(realpath ../scout_mini_sim)" && $cmd == *"ros2 launch scout_mini_sim bringup.launch.py nav:=true gui:=false rviz:=false"* ]]; then
    kill -INT "$pid"
  else
    echo "跳过无法确认来源的进程 $pid"
  fi
done
