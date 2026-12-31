# Jetson Nano 使用动态 IP 时，怎样从手机和电脑打开 Scout Mini 网页

**状态：待选型，尚未在 Jetson Nano 上验证。** 当前 Windows + WSL 仿真继续使用原有配置。本文不启用任何新服务。

希望电脑和手机连入机器人所在的 Wi-Fi 后，使用同一个书签或车身二维码查看地图与相机。预计同时有 1～2 个浏览器，演示现场可能没有互联网，也可能没有路由器管理权限。

## 先分清谁在提供网页

| 环境 | 浏览器访问谁 | 入口与限制 |
| --- | --- | --- |
| 现有仿真，电脑本机 | WSL 内的 FastAPI | `http://127.0.0.1:8288/`，仅本机仿真控制 |
| 现有仿真，手机连电脑热点 | Windows 上的只读入口 | `http://<热点网卡IPv4>:8289/`，仅允许配置的热点网段 |
| 设想中的实车部署 | Jetson Nano 上的只读入口 | 候选地址 `http://scout-mini.local:8289/`，也可使用当次分配的 IP |

固定 `8289` 只能确定访问哪项服务。换 Wi-Fi 后还需要找到提供服务的设备。手机现有二维码指向电脑热点地址，不能直接沿用到 Jetson。实车远程控制的身份验证和授权另行设计，本次只讨论查看。

## 现场条件决定优先验证哪种方案

| 现场条件 | 候选方案 | 能保持不变的内容 | 主要限制 |
| --- | --- | --- | --- |
| 经常更换 Wi-Fi，电脑和手机直接用浏览器 | mDNS，Jetson 运行 Avahi | 主机名和二维码 | 客户端需支持 `.local`，网络需允许组播与设备互访 |
| 长期使用同一台可管理的路由器 | DHCP 地址保留 | 该路由器下的 IP 和二维码 | 需要将实际使用的无线网卡 MAC 与地址绑定，换路由器要重新配置 |
| 答辩现场网络不可控 | 自带已配置的小路由器，或由 Jetson 建热点 | 自己管理的网段和地址 | 前者需携带设备，后者要验证网卡、驱动的 AP 模式和断线恢复 |
| 固定实验台且能统一分配地址 | Jetson 手动配置静态 IP | 指定网络配置下的 IP | 必须避开地址冲突并配置合适的网段和网关 |
| 以后有多台机器人，需要列出在线设备 | 自定义 UDP 发现程序 | 上位机内的设备列表 | 普通浏览器无法直接收发任意 UDP 广播，需要配套程序 |

可以组合使用。例如自带路由器提供 DHCP 保留地址，日常使用域名书签，现场若域名解析失败就改用保留地址。暂不要求为此部署云服务。

## 若试用 mDNS，连接过程是什么

1. Jetson 接入 Wi-Fi，通过 DHCP 获取当前地址。Avahi 在本地网络公布唯一主机名，例如 `scout-mini.local`。多台车可以分别使用 `scout-mini-01`、`scout-mini-02`。
2. 手机访问 `http://scout-mini.local:8289/`，系统通过 mDNS 查询该主机名。IPv4 组播地址为 `224.0.0.251`，UDP 端口为 `5353`。
3. 浏览器获得当前 IP 后，使用 TCP `8289` 请求网页、状态、地图和相机。mDNS 只负责名称解析，网页数据不经由 Avahi 传输。
4. 换网后，设备重新获取 IP 并公布名称。旧连接可能中断，应测试重新打开原书签能否恢复。确认名称稳定后再打印二维码。

Ubuntu 上可通过 `/etc/avahi/avahi-daemon.conf` 的 `[server]` 节设置 `host-name=scout-mini`，也可沿用系统主机名。正式配置前先检查系统是否已有 Avahi，避免影响同机其他服务。

## 实车移植时需要核对的代码

| 位置 | 当前行为 | 实车候选改动 |
| --- | --- | --- |
| [配置示例](../config.example.yaml) 和 [settings.py](../settings.py) | 热点地址、来源网段和对外 URL 相互关联，校验具体 IPv4 地址 | 将监听地址、浏览器访问名称和允许来源分开配置。换网时重新确认可信网段 |
| [hotspot.py](../hotspot.py) | 按配置 IP 和端口严格匹配 HTTP Host，二维码使用相同 URL | 若选 mDNS，应明确允许指定主机名及当前 IP，保留路径、方法和来源限制。只装 Avahi 仍可能收到 403 |
| [main.py](../main.py) 和 [server.py](../server.py) | FastAPI 在回环地址提供仿真控制，限制主机名 | 保留本地控制边界。先单独部署只读入口，避免把仿真控制接口直接暴露到 Wi-Fi |

`0.0.0.0` 是监听所有 IPv4 接口的通配地址，不能作为手机书签。当前配置校验也不接受它作为热点地址。若考虑通配监听，需要先限定可信接口和来源。现有只读入口使用明文 HTTP，无登录，连接该网络的其他获准设备也能看到画面与历史记录。

## 实测与故障定位

试验时在 Jetson 上运行 `ip -br -4 addr` 查 Wi-Fi 地址，用 `ss -ltn` 查看只读端口是否监听。若使用 Avahi，再用 `systemctl is-active avahi-daemon` 检查服务。Windows 上可用 `Test-NetConnection scout-mini.local -Port 8289` 查看解析结果和 TCP 连通性。

| 现象 | 优先检查 |
| --- | --- |
| 用数字 IP 和域名都打不开 | 核对本次 IP、端口、监听接口和防火墙。访客 Wi-Fi 或校园网可能隔离客户端，此时换成 IP 也无效 |
| IP 能打开，域名无法解析 | 检查 Avahi、主机名冲突、客户端对 `.local` 的支持、组播限制及 VPN 影响 |
| 域名已解析，但网页返回 403 | 比较 HTTP Host、允许的来源网段和实际客户端地址 |
| 网页返回 502 | 检查只读入口到本机 FastAPI 的连接和端口 |
| 能打开网页，地图或相机不更新 | 检查 `/api/v1/status`、ROS 2 话题与时间戳，单独排查数据源 |

### 选型记录

下面的表格留给实车测试填写。每次记录网络类型、手机系统、浏览器和失败现象。读写权限测试仅在无执行器的仿真环境进行。

| 场景 | 通过条件 | 结果 |
| --- | --- | --- |
| Jetson 重启并取得新 IP | 原书签或二维码仍能打开，记录恢复耗时 | 待测 |
| 从实验室路由器切换到电脑热点 | 手机和电脑重新加入同一网络后能查看，记录是否需改配置 | 待测 |
| 无互联网，手机和电脑同时访问 | 两端地图、相机和状态持续刷新 | 待测 |
| 域名解析不可用 | 能通过预先约定的方式查到当前 IP，或切换到自带路由器 | 待测 |
| 仿真权限回归 | 只读端拒绝提交和取消任务，配置文件不可下载，局域网不能访问控制端 | 待测 |

**最终方案、备用入口、二维码内容与选择理由均待实测后填写。**

## 参考资料

- [RFC 6762 · Multicast DNS](https://www.rfc-editor.org/rfc/rfc6762.html)
- [Ubuntu · Avahi 配置手册](https://manpages.ubuntu.com/manpages/jammy/man5/avahi-daemon.conf.5.html)
- [Microsoft · Windows 的 mDNS 支持](https://techcommunity.microsoft.com/blog/networkingblog/mdns-in-the-enterprise/3275777)
- [Android · .local 名称解析](https://source.android.com/docs/core/ota/modular-system/dns-resolver)
- [Apple · Bonjour 与 .local](https://support.apple.com/en-us/101903)
- [TP-Link · DHCP 地址保留示例](https://www.tp-link.com/us/support/faq/187/)
