# Scout Mini 仿真控制台

使用 FastAPI 和 ROS 2 Humble 在浏览器查看 Scout Mini 的栅格地图、机器人位姿、相机与规划路径。本机可以向 Nav2 提交预设仿真目标，手机通过 Windows 移动热点查看进度。空间记忆和任务回放读取本地实验记录。

| 入口 | 默认端口 | 能做什么 |
| --- | --- | --- |
| [电脑本机](http://127.0.0.1:8288/) | TCP 8288 | 监控、发起和取消仿真导航 |
| Windows 热点地址 | TCP 8289 | 仅查看。手机和电脑通过此入口都不能控制导航 |

仅用于可信网络内的仿真演示。只读入口没有登录，热点内允许访问的设备可查看相机、任务与历史照片。请勿开放到公网或接入实车。

**[Jetson Nano 动态 IP 与局域网访问方案](docs/jetson-network.md)** 记录了 mDNS、DHCP 地址保留、自建热点等候选方案和验证清单，实车选型待定。

## 首次配置

在 Ubuntu 22.04 或对应的 WSL 发行版中进入项目根目录。准备系统 Python 3.10、venv、Pillow、NumPy 和 PyYAML。启动脚本会加载 Ubuntu 系统的 Python 包以匹配 ROS 2 环境。

```bash
sudo apt install python3-venv python3-pil python3-numpy python3-yaml
/usr/bin/python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp -n config.example.yaml config.yaml
```

编辑本机 `config.yaml`，启动时读取。已有本机配置无需覆盖。端口被占用时程序会报错。

- `simulation.directory` 指向配套仿真目录，默认在同级的 `scout_mini_sim`。相对路径从本项目根目录解析，环境变量 `SCOUT_SIM` 可覆盖此路径。
- `simulation.preferred_mission` 可填某个任务目录名，留空时默认选照片最多的任务。`simulation.topics`、`goals` 等设置话题、预设导航点和轨迹采样。仿真域限定为 87。
- `desktop` 设置本机回环地址和端口。`hotspot` 设置热点网卡 IPv4、网段、端口和上游超时。示例地址只用于说明，需按实际网卡修改。`display` 管理刷新及回放时间。
- 仓库不包含仿真工程、地图或实验数据。两种模式均需在仿真目录下提供 `maps/laboratory.pgm` 和 `maps/laboratory.yaml`（含 resolution 和 origin）。可选的历史记录来自 `data/missions/*/result.json` 和 `data/survey*/inventory.json` 及其对应图片。请使用配套实验室地图并核对预设目标与房间标注。

## 在 Ubuntu 中运行

仅查看本地回放可执行 `./run.sh demo`。要连接实时仿真，先准备 ROS 2 Humble、Nav2 和配套仿真工程。

1. 在仿真工程目录运行 `./run.sh nav:=true gui:=false rviz:=false`。已运行导航仿真时跳过。需要 RViz 时可改用 `./run.sh nav:=true`。
2. 在本项目目录另开终端运行 `./run.sh sim`。此模式使用 `ROS_DOMAIN_ID=87`、`ROS_LOCALHOST_ONLY=1`。
3. 打开 [实时监控](http://127.0.0.1:8288/)、[空间记忆](http://127.0.0.1:8288/#memory)、[任务回放](http://127.0.0.1:8288/#replay) 或 [系统状态](http://127.0.0.1:8288/#system)。关闭浏览器不会取消导航，避免其他客户端同时发送目标。
4. 等待导航结束或确认取消，再用 Ctrl+C 退出各个前台服务。`./stop-preview.sh` 只适用于已在 `output/` 登记进程的本地预览。

## 通过 Windows 热点查看

先确认 Windows 浏览器可以打开本机 8288，开启移动热点，并让手机连接该 Wi-Fi。Windows Python 需要 PyYAML，停止后台进程用 psutil，生成二维码用 OpenCV、NumPy 和 Pillow。

在 Windows PowerShell 中进入项目目录，使用能访问上述依赖的 Python。

```powershell
python .\hotspot.py --config
python .\hotspot.py --qr
python -u .\hotspot.py
```

使用手机浏览器打开终端打印的 HTTP 地址，或扫描本机生成的 `output/hotspot.png`。只读服务只允许查询指定路径，隐藏导航操作并拒绝写入请求。前台按 Ctrl+C 退出。若是后台启动，使用同一 Python 执行 `python .\hotspot.py --stop`。

若连接超时，检查网卡地址、网段和 Windows 防火墙。仅为运行该服务的 Python、热点本地地址、热点来源网段和只读 TCP 端口配置入站许可。更改地址或端口后更新规则及二维码。若收到 502，检查本机 FastAPI。不要把 8288 共享到局域网。

## 数据与边界

- 实时地图直接订阅可靠、Transient Local 的 /map，保留分辨率与原点位姿，转为 PNG。网页将地图和标记同时旋转到 +X 向上、+Y 向左。历史页单独读取 laboratory.pgm 和 laboratory.yaml。仿真只支持本实验室布局，房间标签和三个导航点按实验室布局配置。
- 导航通过 /navigate_to_pose Action 执行，单进程内限制一个活动目标，收到 Nav2 终态后更新。取消针对本次网关目标，不代替急停。任务状态与行驶轨迹仅驻内存，服务重启不会接管先前的目标。浏览器同源校验不等于登录鉴权。禁止用于实车或对公网开放。
- P8 巡视取自 data/survey*/inventory.json 和原始 RGB 证据，P7/P9 等历史任务从 data/missions 读取。回放使用观察位及保存照片，播放间隔为演示节奏。无照片的记录显示其业务结果。当前不执行新的模型搜索、巡视或实车命令。
- 页面默认每 500 ms 读取位姿与状态，监控页每秒约两次请求 JPEG。未连接时明确显示不可用。图像和 TF 超过两秒未更新时隐藏。

## 验证和隐私

在仿真与网页服务运行时，用 Ubuntu 的 `/usr/bin/python3 tests/check_live.py` 检查双客户端、栅格和历史图片。Windows 使用 `python .\tests\check_live.py --hotspot` 并安装 NumPy 和 Pillow，还可核对只读限制。

只提交 [示例配置](config.example.yaml)。本机配置、虚拟环境、截图、日志、地图、回放和相机数据由 Git 忽略。不要把凭据写入示例、前端代码或公开问题中。

## 许可证

[MIT](LICENSE)
