#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")"
export PATH=/usr/local/bin:/usr/bin:/bin
export SCOUT_ROS=0
case "${1:-demo}" in
  demo) ;;
  sim)
    source /opt/ros/humble/setup.bash
    export ROS_LOCALHOST_ONLY=1 SCOUT_ROS=1
    ;;
  *) echo "Usage: ./run.sh [demo|sim]"; exit 2 ;;
esac
# Reuse Ubuntu's ROS-compatible NumPy, YAML and Pillow without overriding the venv.
exec .venv/bin/python -c 'import sys; sys.path.append("/usr/lib/python3/dist-packages"); import server; server.start()'
