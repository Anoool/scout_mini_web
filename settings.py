"""Shared by Windows viewer and WSL console. Reject unsafe binds and invalid settings."""
from ipaddress import IPv4Address, IPv4Network
import math
import os
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / 'config.yaml'
if not CONFIG_PATH.is_file():
    raise FileNotFoundError('请先复制 config.example.yaml 为 config.yaml，按实际环境修改配置')
CONFIG = yaml.safe_load(CONFIG_PATH.read_text(encoding='utf-8'))
DESKTOP, MOBILE = CONFIG['desktop'], CONFIG['hotspot']
DISPLAY, ROS = CONFIG['display'], CONFIG['simulation']
SIM = (ROOT / Path(os.getenv('SCOUT_SIM', ROS.get('directory', '../scout_mini_sim'))).expanduser()).resolve()
NETWORK = IPv4Network(MOBILE['subnet'])
ADDRESS = IPv4Address(MOBILE['host'])
URL = f"http://{ADDRESS}:{MOBILE['port']}/"


def limit(section, key, low, high):
    v = section[key]
    if type(v) is not int or not low <= v <= high:
        raise ValueError(f"invalid {key}: {v}")


for site in (DESKTOP, MOBILE):
    limit(site, 'port', 1024, 65535)
if DESKTOP['host'] != '127.0.0.1' or DESKTOP['port'] == MOBILE['port']:
    raise ValueError('Desktop must be loopback, distinct from the hotspot port')
if (NETWORK.prefixlen < 24 or ADDRESS not in NETWORK or not ADDRESS.is_private
        or ADDRESS.is_loopback or ADDRESS.is_link_local or ADDRESS.is_unspecified
        or ADDRESS in (NETWORK.network_address, NETWORK.broadcast_address)):
    raise ValueError('A dedicated private hotspot address and /24 or smaller subnet are required')
limit(MOBILE, 'upstream_timeout_s', 1, 15)
limit(DISPLAY, 'poll_ms', 200, 5000)
limit(DISPLAY, 'replay_ms', 500, 15000)
limit(ROS, 'tick_ms', 20, 1000)
limit(ROS, 'trail_points', 2, 10000)
if ROS['domain'] != 87 or not .1 <= ROS['stale_seconds'] <= 10 or not .001 <= ROS['trail_step_m'] <= 1:
    raise ValueError('Invalid simulation settings')
GOALS = {k: tuple(map(float, v)) for k, v in ROS['goals'].items()}
if set(GOALS) != {'A','B','home'} or any(len(v) != 3 or not all(map(math.isfinite, v)) for v in GOALS.values()):
    raise ValueError('Invalid observation goals')
