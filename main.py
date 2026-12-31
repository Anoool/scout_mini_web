"""Local, simulation console for the Scout Mini laboratory simulation."""
import json
import os
import re
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path

import yaml
from settings import DISPLAY, DESKTOP, URL, SIM, ROS
from PIL import Image
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent
DATA = SIM / "data"
MISSIONS = DATA / "missions"
ID = re.compile(r"\d{8}_\d{6}_\d{6}")
SURVEY = re.compile(r"survey\d+")
PREFERRED = ROS.get("preferred_mission")


def read_json(file):
    return json.loads(file.read_text(encoding="utf-8"))


def safe_file(path):
    if not path.resolve().is_relative_to(DATA.resolve()) or not path.is_file():
        raise HTTPException(404, "记录不存在")
    return path


def prepare_map():
    config = yaml.safe_load((SIM / "maps/laboratory.yaml").read_text())
    image = Image.open(SIM / "maps/laboratory.pgm").convert("L")
    # Occupancy data: leave unknown cells transparent over the grid.
    rgba = Image.new("RGBA", image.size)
    colors = {0: (95, 120, 151, 255), 254: (245, 249, 254, 255)}
    rgba.putdata([colors.get(v, (0, 0, 0, 0)) for v in image.getdata()])
    buf = BytesIO()
    rgba.save(buf, "PNG")
    return buf.getvalue(), dict(width=image.width, height=image.height,
                                resolution=config["resolution"], origin=config["origin"])


def task_summary(file):
    row = read_json(safe_file(file))
    key = file.parent.name
    views = [v for v in row.get("attempts", []) if re.fullmatch(r"live_\d+\.jpg", v.get("image") or "")
             and (file.parent / v["image"]).is_file()]
    return dict(id=key, mode=row.get("mode", "legacy"), text=row["instruction"],
                status=row["status"], count=len(views), run=row.get("run")), views


def history():
    rows = []
    for file in sorted(MISSIONS.glob("*/result.json"), reverse=True):
        if not ID.fullmatch(file.parent.name):
            continue
        try:
            rows.append(task_summary(file)[0])
        except (KeyError, ValueError, OSError, HTTPException):
            continue  # Ignore incomplete, moving or invalid records.
    return rows


@asynccontextmanager
async def lifespan(app):
    app.state.png, app.state.map = prepare_map()
    app.state.monitor = None
    if os.environ.get("SCOUT_ROS") == "1":
        from monitor import Monitor
        app.state.monitor = Monitor()
    try:
        yield
    finally:
        if app.state.monitor:
            app.state.monitor.close()


app = FastAPI(title="Scout Mini · 仿真控制台", version="0.2", lifespan=lifespan,
              swagger_ui_parameters={"validatorUrl": None})
api = "/api/v1"


@app.get(api + "/view")
def view():
    return dict(readonly=False, hotspot=URL, **DISPLAY)


@app.get(api + "/history")
def list_records():
    rows = history()
    default = next((r for r in rows if r["id"] == PREFERRED), None)
    if not default:
        default = max(rows, key=lambda r: r["count"], default={})
    surveys = sorted(p.name for p in DATA.glob("survey*") if SURVEY.fullmatch(p.name)
                     and (p / "inventory.json").is_file())
    return dict(records=rows, default=default.get("id"), surveys=surveys, map=app.state.map)


@app.get(api + "/history/{key}")
def record(key: str):
    if not ID.fullmatch(key):
        raise HTTPException(404)
    summary, views = task_summary(MISSIONS / key / "result.json")
    frames = []
    for v in views:
        outcome = v.get("result") or ("confirmed" if v.get("confirmed") else "observed")
        frames.append(dict(image=f"{api}/images/{key}/{v['image']}", pose=v.get("arrived_pose"),
                           result=outcome, box=v.get("box"), target=v.get("live_xyz_m"),
                           support=v.get("detection", {}).get("support")))
    return {**summary, "frames": frames}


@app.get(api + "/images/{key}/{name}")
def image(key: str, name: str):
    if not ID.fullmatch(key) or not re.fullmatch(r"live_\d+\.jpg", name):
        raise HTTPException(404)
    return FileResponse(safe_file(MISSIONS / key / name), media_type="image/jpeg")


@app.get(api + "/memory/{survey}")
def memory(survey: str):
    if not SURVEY.fullmatch(survey):
        raise HTTPException(404)
    objects = read_json(safe_file(DATA / survey / "inventory.json"))
    results = []
    for obj in objects:
        views = []
        for v in obj["views"]:
            obs = v["evidence"]["observation_id"]
            index = int(obs.rsplit(".", 1)[-1])
            views.append(dict(image=f"{api}/evidence/{survey}/{index}", box=v["box"], stop=v["stop"]))
        results.append(dict(name=obj["label"], room=obj["room"], target=obj["position"], views=views))
    return results


@app.get(api + "/evidence/{survey}/{index}")
def evidence(survey: str, index: int):
    if not SURVEY.fullmatch(survey) or not 0 <= index < 1000:
        raise HTTPException(404)
    rgb = DATA / survey / "memory/evidence/rgb"
    file = next(rgb.glob(f"*_t1_{index}.png"), None)
    if not file:
        raise HTTPException(404)
    return FileResponse(safe_file(file), media_type="image/png")


@app.get(api + "/map")
async def laboratory():
    m = app.state.monitor
    png = m.grid[0] if m and m.grid else None
    if m and not png:
        raise HTTPException(503, "等待 /map")
    return Response(png or app.state.png, media_type="image/png", headers={"Cache-Control":"no-store"})


@app.get(api + "/map/archive")
async def archive():
    return Response(app.state.png, media_type="image/png")


@app.get(api + "/status")
async def status():
    monitor = app.state.monitor
    if monitor:
        return monitor.status()
    return dict(source="offline", pose=None, camera=False)


@app.get(api + "/camera/snapshot")
async def snapshot():
    monitor = app.state.monitor
    jpg = monitor.snapshot() if monitor else None
    if not jpg:
        raise HTTPException(503, "相机暂无有效数据")
    return Response(jpg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


from fastapi import Request
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware
from typing import Literal
from uuid import UUID

app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost",DESKTOP["host"]])


class Navigation(BaseModel):
    destination: Literal["A", "B", "home"]
    request_id: UUID


def simulator(request):
    if request.headers.get("origin") != f"http://{request.headers.get('host')}" or request.headers.get("x-scout") != "sim":
        raise HTTPException(403, "只接受本机控制台操作")
    if not app.state.monitor:
        raise HTTPException(503, "回放模式无法导航")
    return app.state.monitor


@app.post(api + "/tasks", status_code=202)
async def navigate(request: Request, body: Navigation):
    return simulator(request).submit(body.destination, str(body.request_id))


@app.post(api + "/tasks/{key}/cancel", status_code=202)
async def cancel(request: Request, key: str):
    return simulator(request).cancel(key)


app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="web")
