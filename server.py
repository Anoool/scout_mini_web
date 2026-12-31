import os
import uvicorn
from settings import DESKTOP, ROS


def start():
    if os.getenv("SCOUT_ROS") == "1":
        os.environ["ROS_DOMAIN_ID"] = str(ROS["domain"])
    uvicorn.run("main:app", **{k: DESKTOP[k] for k in ("host", "port")}, access_log=False)
