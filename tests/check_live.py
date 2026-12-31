"""Read-only verification against the running console, including two simultaneous clients."""
import io
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image


import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from settings import DESKTOP, URL, SIM

hotspot = '--hotspot' in sys.argv
base = URL if hotspot else f"http://{DESKTOP['host']}:{DESKTOP['port']}/"
http = build_opener(ProxyHandler({}))


def check_viewer():
    assert get('view')['readonly'] is hotspot
    if not hotspot:
        return
    for method, path, expected in [
        ('GET', 'config.yaml', 404), ('GET', 'docs', 404),
        ('POST', 'api/v1/tasks', 405), ('POST', 'api/v1/tasks/test/cancel', 405),
    ]:
        try:
            with http.open(Request(base + path, method=method), timeout=5):
                raise AssertionError(f'Unexpected access to {path}')
        except HTTPError as e:
            assert e.code == expected, (path, e.code)
    print('Read-only checks passed')


def get(path):
    with http.open(base + "api/v1/" + path, timeout=5) as response:
        if response.headers.get_content_type() == "application/json":
            return json.load(response)
        return Image.open(io.BytesIO(response.read()))


def check_client(i):
    s = get("status")
    assert s["source"] == "simulation" and s["pose"] and s["camera"]
    assert get("camera/snapshot").size == (640,360)
    return s["map"]


if __name__ == "__main__":
    check_viewer()
    with ThreadPoolExecutor(2) as pool:
        maps = list(pool.map(check_client, range(8)))
    assert all(m == maps[0] for m in maps)
    image = np.array(get("map"))
    source = np.array(Image.open(SIM / "maps/laboratory.pgm"))
    assert np.array_equal(image[:,:,3] == 0, source == 205)
    assert np.array_equal(image[:,:,0] == 80, source == 0)
    assert np.array_equal(image[:,:,0] == 248, source == 254)
    print("Grid matches:", source.shape, "cells:", source.size)
    lib = get("history")
    n = 0
    for row in lib["records"]:
        for v in get("history/"+row["id"])["frames"]:
            assert get(v["image"].split("/api/v1/")[1]).size == (640,360)
            n += 1
    print("History:", len(lib["records"]), "photos:", n)
    for key in lib["surveys"]:
        objects = get("memory/"+key)
        for o in objects:
            for v in o["views"]:
                assert get(v["image"].split("/api/v1/")[1]).size == (640,360)
        print(key, len(objects))
