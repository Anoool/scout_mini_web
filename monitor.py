"""Only the local Scout Mini simulation. No velocity, shell or real-car endpoints."""
import math
import os
import threading
import time
import zlib
from io import BytesIO

import numpy as np
from PIL import Image
from fastapi import HTTPException
import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import QoSProfile, DurabilityPolicy, ReliabilityPolicy
from rclpy.signals import SignalHandlerOptions
from rclpy.parameter import Parameter
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import OccupancyGrid, Path, Odometry
from sensor_msgs.msg import CompressedImage
from tf2_ros import Buffer, TransformListener, TransformException

from settings import GOALS, ROS
TOPICS = ROS["topics"]
ACTIVE = {"accepted", "running", "canceling", "unknown"}
now = time.monotonic


def yaw(q):
    return math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z))


def encode_map(msg):
    info = msg.info
    cells = np.frombuffer(msg.data, dtype=np.int8).reshape(info.height, info.width)
    rgba = np.zeros((*cells.shape, 4), dtype=np.uint8)
    rgba[cells == 0] = [248, 251, 255, 255]
    rgba[cells > 0] = [80, 106, 140, 255]
    buf = BytesIO()
    Image.fromarray(rgba[::-1]).save(buf, format="PNG")
    p = info.origin.position
    return buf.getvalue(), dict(width=info.width, height=info.height, resolution=info.resolution,
        origin=[p.x, p.y, yaw(info.origin.orientation)], frame=msg.header.frame_id,
        version=str(zlib.crc32(msg.data)), occupied=int((cells > 0).sum()))


class Monitor:
    def __init__(self):
        if os.getenv("ROS_DOMAIN_ID") != str(ROS["domain"]) or os.getenv("ROS_LOCALHOST_ONLY") != "1":
            raise RuntimeError("需要仿真域 87 和本机隔离")
        rclpy.init(args=[], signal_handler_options=SignalHandlerOptions.NO)
        n = self.node = Node("scout_web", parameter_overrides=[Parameter("use_sim_time", value=True)])
        self.tf = Buffer()
        self.listener = TransformListener(self.tf, n)
        self.lock = threading.RLock()
        self.grid = self.pose = self.jpg = self.speed = None
        self.pose_time = self.frame_time = self.speed_time = self.path_time = 0
        self.stamp = None
        self.ready = False
        self.trail, self.path = [], []
        self.task = dict(state="idle")
        self.handle = None
        self.sent = self.cancel_sent = False
        self.seen = set()
        self.nav = ActionClient(n, NavigateToPose, TOPICS["navigation"])
        sensor = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        n.create_subscription(OccupancyGrid, TOPICS["map"], self.on_map, latched)
        n.create_subscription(CompressedImage, TOPICS["camera"], self.on_frame, sensor)
        n.create_subscription(Path, TOPICS["path"], self.on_path, sensor)
        n.create_subscription(Odometry, TOPICS["odom"], self.on_odom, sensor)
        self.timer = n.create_timer(ROS["tick_ms"]/1000, self.tick)
        self.thread = threading.Thread(target=rclpy.spin, args=(n,), daemon=True)
        self.thread.start()

    def on_map(self, msg):
        if msg.header.frame_id == "map":
            self.grid = encode_map(msg)

    def on_frame(self, msg):
        if "jpeg" in msg.format.lower():
            with self.lock:
                self.jpg, self.frame_time = bytes(msg.data), now()

    def on_odom(self, msg):
        with self.lock:
            self.speed, self.speed_time = msg.twist.twist.linear.x, now()

    def on_path(self, msg):
        if msg.header.frame_id == "map":
            with self.lock:
                self.path = [[p.pose.position.x, p.pose.position.y] for p in msg.poses]
                self.path_time = now()

    def tick(self):
        with self.lock:
            self.ready = self.nav.server_is_ready()
            try:
                t = self.tf.lookup_transform("map", "base_link", rclpy.time.Time())
                p = t.transform.translation
                if self.stamp != t.header.stamp:
                    self.stamp = t.header.stamp
                    self.pose_time = now()
                    self.pose = dict(x=p.x, y=p.y, yaw=yaw(t.transform.rotation))
                    if not self.trail or math.dist(self.trail[-1], [p.x,p.y]) > ROS["trail_step_m"]:
                        self.trail = self.trail[1-ROS["trail_points"]:] + [[p.x,p.y]]
            except TransformException:
                self.pose = None
            state = self.task["state"]
            if state == "canceling":
                if not self.sent:
                    self.task["state"] = "canceled"
                elif self.handle and not self.cancel_sent:
                    self.cancel_sent = True
                    self.handle.cancel_goal_async()
            elif state == "accepted" and not self.sent:
                if not self.available():
                    self.task["state"] = "failed"
                    return
                self.sent = True
                x, y, angle = GOALS[self.task["destination"]]
                goal = NavigateToPose.Goal()
                goal.pose.header.frame_id = "map"
                goal.pose.header.stamp = self.node.get_clock().now().to_msg()
                goal.pose.pose.position.x, goal.pose.pose.position.y = x, y
                goal.pose.pose.orientation.z = math.sin(angle/2)
                goal.pose.pose.orientation.w = math.cos(angle/2)
                self.nav.send_goal_async(goal).add_done_callback(self.accepted)

    def accepted(self, future):
        with self.lock:
            if future.exception():
                self.task["state"] = "unknown"
                return
            self.handle = future.result()
            if not self.handle.accepted:
                self.task["state"] = "failed"
                return
            if self.task["state"] != "canceling":
                self.task["state"] = "running"
            self.handle.get_result_async().add_done_callback(self.finished)

    def finished(self, future):
        with self.lock:
            code = future.result().status if not future.exception() else 0
            self.task["state"] = {4:"succeeded", 5:"canceled", 6:"failed"}.get(code, "unknown")
            self.path = []

    def available(self):
        return bool(self.ready and self.pose and self.grid and now()-self.pose_time < ROS["stale_seconds"])

    def submit(self, dest, key):
        with self.lock:
            if key == self.task.get("id"):
                return self.task.copy()
            if key in self.seen or self.task["state"] in ACTIVE:
                raise HTTPException(409, "任务重复或已有任务正在执行")
            if not self.available():
                raise HTTPException(503, "等待仿真定位和导航就绪")
            self.seen.add(key)
            self.sent = self.cancel_sent = False
            self.handle = None
            self.task = dict(id=key, state="accepted", destination=dest, target=GOALS[dest][:2])
            return self.task.copy()

    def cancel(self, key):
        with self.lock:
            if key != self.task.get("id"):
                raise HTTPException(404, "找不到活动任务")
            if self.task["state"] in ("accepted","running"):
                self.task["state"] = "canceling"
            return self.task.copy()

    def snapshot(self):
        with self.lock:
            return self.jpg if now()-self.frame_time < ROS["stale_seconds"] else None

    def status(self):
        with self.lock:
            def age(t):
                return round((now()-t)*1000) if t else None
            return dict(source="simulation", pose=self.pose if now()-self.pose_time < ROS["stale_seconds"] else None,
                camera=self.snapshot() is not None, pose_ms=age(self.pose_time), frame_ms=age(self.frame_time),
                speed=self.speed if now()-self.speed_time<ROS["stale_seconds"] else None, map=self.grid and self.grid[1],
                path=self.path if now()-self.path_time < ROS["stale_seconds"] else [], trail=self.trail[:],
                ready=self.available(), task=self.task.copy())

    def close(self):
        rclpy.shutdown()
        self.thread.join(timeout=3)
        if not self.thread.is_alive():
            self.node.destroy_node()
