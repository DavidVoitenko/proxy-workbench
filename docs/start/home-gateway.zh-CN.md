---
layout: guide
lang: zh-CN
title: "全家共享 VPN：游戏机、电视、iPhone"
description: "只需更改网关和 DNS，即可通过一台 Linux Docker 容器连接 PlayStation、Xbox、Switch、Apple TV、电视或手机。"
entrance: open
order: 34
---

# 全家共享 VPN：游戏机、电视、iPhone

[English](home-gateway.md)

## 适合我吗？

**您需要准备：**

- 一台保持长期开机、并通过 **网线（Ethernet）** 连接到路由器的 Linux 电脑（安装 64 位系统的 Raspberry Pi、迷你主机，或支持 Docker `macvlan` 的 NAS）。
- Linux 内核 **4.11 或更高版本**、`/dev/net/tun` 以及 `nf_tables`（默认封闭模式需要）。许多旧款 NAS（包括不少 Synology 机型）在重启后缺少 `/dev/net/tun` 或运行内核 4.4，不符合要求。请先在 Linux 电脑上检查：

  ```sh
  uname -r; ls /dev/net/tun /proc/sys/net/ipv4/ip_unprivileged_port_start
  ```

  内核版本必须为 `4.11` 或更高，且两个路径都必须存在。
- 此模式不支持 Linux 电脑的 Wi-Fi（`macvlan` 需要有线网卡），Windows 和 Mac 上的 Docker 也无法给容器分配家庭网络中的独立地址。

**什么时候更适合其他方法：**

如果您没有长期开机且插着网线的 Linux 电脑，Docker 网关不适合您。但您仍然可以在 [Mac 或 Windows 上运行网页网关](#没有-linux在-mac-或-windows-上使用)供指定设备使用（支持 HTTP 和带可见网站名称的 HTTPS）；如果电视只能修改 DNS，也可以使用[电视纯 DNS 模式](#如果您只能更改-dns)。此外还有其他方法：

- [Xbox](xbox.zh-CN.md)：使用 Windows 移动热点、Windows 电脑网线共享，或路由器。
- [PlayStation](playstation.zh-CN.md) 和 [Nintendo Switch](nintendo-switch.zh-CN.md)：使用 Android 手机或电脑提供的代理。
- [Android TV 和 Google TV](android-tv.zh-CN.md)：直接在电视上安装 Workbench VPN。
- Samsung、LG 和 Apple TV：使用 HDMI 线、整屏投屏或路由器（见[电视、游戏机或路由器](tv-console-router.zh-CN.md)）。

您只需在这台 Linux 电脑上运行一个容器，然后在设备上更改 **IP**、**网关** 和 **DNS**。游戏机和电视上无需安装任何东西，路由器也保持原样。

> **坦诚说明限制：** 免费服务器属于陌生人，对方能看到您家中打开了哪些网站（[我们列表](../vpn/finance-domain-sources.md)中的银行、支付服务、卖家账号和政务服务会直接连接，除非您开启了隐藏地址）。免费服务器适合商店、视频和下载，**不适合**与朋友联机玩游戏：它们联机延迟高，而且经常不支持 UDP。如果需要联机或全家日常使用，建议用[您自己的服务器](i-have-a-key.zh-CN.md)。

### 如果您只能更改 DNS

在 Mac 或 Windows 电脑上，您可以为只能修改 DNS 的电视运行一个精简的纯 DNS 模式：

```sh
python -m proxy_workbench.vpn.home.desktop tv --host 192.168.1.10 --device 192.168.1.60 --port 19101 --site example.com --router-dns 192.168.1.1 --allow-direct
```

工作原理：

- 只有通过 `--device` 指定的设备才会收到响应。它不是开放式解析器，且每个请求都有严格的大小和速率限制。
- 对于通过 `--site` 列出的每个网站（及其子域名），DNS 会返回这台电脑的地址，并拒绝 IPv6 和 HTTPS/SVCB 快捷记录。
- 带有可见网站名称（SNI）的 HTTPS 连接会原封不动地经由您固定的个人服务器端口（`--port`）转发。该端口必须指向您自己的 TLS、Reality 或 WireGuard 服务器，且须关闭隐藏地址并使用普通（单重）保护。
- 其他网站及其 DNS 会经由 `--router-dns` 直接连接。您必须显式传入 `--allow-direct` 以确认这一点。

坦诚说明限制：

- 仅支持带有可见网站名称的 HTTPS。加密 ClientHello（ECH）和自带 DNS 的应用不会被接管。
- 如果开启了更强的保护（断网保护、隐藏地址、双重保护或 Tor），程序会拒绝启动。
- 要切回普通网络，请按 `Ctrl+C` 停止命令，并将电视的 DNS 改回 **自动**。

Linux Docker 容器目前仍没有纯 DNS 模式。您也可以[在路由器上使用自己的服务器](home-router.zh-CN.md)。对于支持填写代理、用户名和密码的应用，请参阅 [Home Assistant](home-assistant-vpn.zh-CN.md)。

### 如果您使用 Starlink

您需要在路由器上使用网口或兼容的转接器，并用网线连接 Linux 电脑。电视必须能在同一家庭网络中访问到它。互相隔离的访客网络可能会导致电视打不开检查页面。请按下方示例使用您自己的网段地址。路由器保持普通模式即可，无需开启 Bypass 或向互联网开放端口。

## 设置步骤

1. 将 [compose.gateway.yml](../../compose.gateway.yml) 下载到有线 Linux 电脑（Raspberry Pi、迷你主机或兼容 NAS）上的一个文件夹中。
2. 在同目录下创建 `.env` 文件，填入您的有线网卡名称、家庭子网、路由器地址，以及给容器分配的空闲地址（用单引号括起来）：

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   在这台电脑上运行 `ip route` 可以看到这些数字。在 `default via 192.168.1.1 dev eth0` 这一行中，`via` 后面是路由器地址，`dev` 后面是网卡名称。`PW_NET_CARD` 必须是插着网线连向路由器的有线网卡，不能是 Wi-Fi。容器地址请选择网段内无人使用的地址，最好靠后一些。

   已经有密钥或订阅？把它填进 `PW_VPN_KEY='...'`，并删掉 `PW_VPN_STRANGERS`。
3. 启动容器：`docker compose -f compose.gateway.yml up -d`。
4. 等待 `docker compose -f compose.gateway.yml ps` 显示 `healthy`。
5. 查看每台设备要填的具体数字和步骤，以及当前服务器的国家/地区和延迟：

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

6. 在 PlayStation、Xbox、Switch、Apple TV、电视（Android TV、Google TV、Samsung 或 LG）、iPhone、Android 或 Windows 设备上打开网络设置，选择 **手动**（或 **静态**）IP 和 DNS，填入上面命令输出的全部四个数值：设备 IP 地址、子网掩码（或前缀长度）、网关（路由器）和 DNS。在 iPhone 上，请先在 **配置 IP** 中点按 **存储**，再打开 **配置 DNS**，删除旧条目，添加 DNS 地址并点按 **存储**。

## 电视设置步骤

不同型号和年份的菜单名称可能略有差异。请填入 `steps` 命令输出的四个数字（设备 IP、子网掩码或前缀长度、网关和 DNS）。**网关** 和 **DNS** 都填写容器地址。

- **Android TV / Google TV：** 如果电视允许安装 APK 文件，直接在电视上安装 [Workbench VPN](android-tv.zh-CN.md) 更简单，也不需要 Linux 电脑。如果仍要使用家庭网关，请打开 **设置 → 网络和互联网 → 您的 Wi-Fi 或以太网 → IP 设置 → 静态**，依次填入设备 IP、网关、前缀长度（例如 `24`）和 DNS 1。
- **Samsung (Tizen)：** 打开 **设置 → 常规（或连接）→ 网络 → 网络状态 → IP 设置**。将 **IP 设置** 切换为 **手动输入**（如果 **DNS 设置** 单独显示，也切换为 **手动输入**），然后填入 IP 地址、子网掩码、网关和 DNS 服务器。
- **LG (webOS)：** 打开 **设置（齿轮图标）→ 所有设置 → 常规 → 网络**（旧版 webOS 为 **所有设置 → 网络**）。选择 **有线连接（以太网）** 或 **Wi-Fi 连接 → 其他 Wi-Fi 设置 → 高级 Wi-Fi 设置 → 编辑**。关闭 **自动设置**，填入 IP 地址、子网掩码、网关和 DNS 服务器，然后选择 **连接**。
- **Roku：** 无法使用此网关。[Roku 的网络设置](https://support.roku.com/en-us/article/connect-to-wifi)只要求选择有线或 Wi-Fi、网络名称和密码，没有网关或 DNS 填写项。请改用带自有服务器的路由器，或 [Windows 热点](tv-samsung-lg.zh-CN.md#through-a-windows-computer)。

## 我的游戏机真的在走 VPN 吗？

**在有浏览器的设备上**（电视、手机、电脑），打开 `http://` 加上容器地址，例如 `http://192.168.1.250`。几秒后页面会显示以下状态之一：

- *此设备正通过 VPN 上网*，并显示国家/地区和延迟。
- *此设备未通过 VPN 上网*，以及需要填写的内容。
- *目前没有可用的服务器*，以及设备是已断网还是直接连接。

这个页面仅用于查看，上面没有需要点击的按钮，而且只允许使用该容器的设备打开。

当浏览器同时通过地址和域名访问到了网关内部页面，且网关已连接 VPN 时，就会出现绿色的“VPN 正在工作”对勾。这只验证了浏览器的设置，无法确认所有应用或 IPv6。如需分享结果，请只截图包含对勾和三个步骤的方框，避免露出设备地址。

**对于没有浏览器的游戏机**，可以向容器查询过去十分钟内每台设备的连接方式：

```sh
docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container devices
```

```text
Now: the VPN works, delay 48 ms.

Devices of the last 10 minutes:

  Device         Through the VPN   Directly    Refused
  192.168.1.50   5 s ago           -           -
  192.168.1.70   -                 1 min ago   -   (always directly)
  192.168.1.99   -                 -           2 min ago
```

游戏机的地址可以在其网络设置中找到。打开游戏机商店后再看一次：**Through the VPN** 下方的时间应该是最新的。**Refused** 也可能表示未加密的连接：使用免费服务器时，容器会拦截这类连接，以免服务器所有者看到内容。此列表只在容器内存中保留十分钟，且不记录任何网站。

## 为不同设备设置不同规则

所有设置都写在 `.env` 文件中。设备用 IP 地址指定，多个地址之间用英文逗号分隔。因此请给相关设备分配 **固定地址**：在设备上手动填写，或在路由器中保留该地址。修改后请运行 `docker compose -f compose.gateway.yml up -d`。

### VPN 断开时电视继续联网

```sh
PW_VPN_DIRECT_WHEN_DOWN='192.168.1.70'
```

有服务器可用时，电视和其他设备一样走 VPN。没有服务器可用时，电视改为直接上网，其他设备则保持断网。切换大约需要一分钟，一旦服务器恢复，电视会自动重新走 VPN。直连期间，网站会看到您的真实地址，本地被屏蔽的内容也打不开。

如果某台设备同时也写在 `PW_VPN_DEVICES` 中，它会保持断网：该列表表示“仅通过 VPN”。当容器本身关闭时，所有使用它的设备都会断网。

### 儿童模式

```sh
PW_VPN_KIDS='192.168.1.60, 192.168.1.61'
```

对于这些设备，容器会拦截成人网站：约 48,000 个来自公开的 [Steven Black 列表](https://github.com/StevenBlack/hosts)的域名及其所有子域名。容器会通过 VPN 下载该列表并每周更新一次。如果更新失败，会继续使用旧列表。如果完全没有列表（例如首次启动时），这些设备在下载完成前会保持 **无网络**。

**这只是辅助手段，不能保证完全拦截。** 它只认识列表上的域名，新网站仍可能访问到，搜索引擎、即时通讯工具和社交网络中的图片也不会被过滤。孩子也可以通过移动数据、设备上的其他 VPN 或代理、修改网络设置中的地址或网关、路由器仍开启 IPv6，或能隐藏网站名称的浏览器来绕过。此外，由于所有设备共用同一个 DNS，容器无法只为某一台设备开启 DNS 服务的家庭过滤。请同时设置好手机、游戏机或电视自带的家长控制。

### 减少广告

```sh
PW_VPN_BLOCK_ADS='yes'
```

容器会为所有设备拦截广告和跟踪器域名，使用的列表与电脑应用中 **屏蔽广告和跟踪器** 开关相同。这对无法安装广告拦截器的电视很有用。像 YouTube 这样与视频来自同一地址的广告仍会保留。如果某个应用无法正常使用，请删除这一行。

### 游戏

```sh
PW_VPN_UDP='yes'
```

游戏和语音需要 UDP，而许多免费服务器不支持。开启此设置后，容器在连接后最多会测试八台可用服务器，并保留支持 UDP 且延迟最低的一台。这大约需要半分钟，期间下载可能会中断。有人正在玩游戏时，它不会切换服务器。`devices` 和 `steps` 命令会显示延迟。

## 检查 IPv6

此容器只处理 IPv4。如果您的路由器分配 IPv6，设备会保留路由器的 IPv6 地址和 IPv6 DNS，即使没有 VPN 服务器可用，部分流量也会直接绕过 VPN 经路由器出去。

- **如何发现：** 设备网络详情中出现了 IPv6 地址或 IPv6 DNS（带有冒号 `:` 的长地址），查 IP 网站显示的是您原来的地址或国家/地区而非 VPN 国家/地区，或者在没有 VPN 服务器响应时网站仍能打开。
- **如何解决：** 请先在路由器设置中关闭 IPv6（大多数电视、游戏机和手机本身没有 IPv6 开关）。在 Windows 上，您也可以在网络适配器属性中取消勾选 **Internet 协议版本 6 (TCP/IPv6)**。

## 没有 Linux：在 Mac 或 Windows 上使用

如果您没有长期开机的 Linux 电脑，可以在普通的 Mac 或 Windows 电脑上前台运行一个 IPv4 网页网关，供指定设备使用：

```sh
python -m proxy_workbench.vpn.home.desktop gateway --host 192.168.1.10 --device 192.168.1.60 --port 19101 --ipv4-only
```

- `--host` 是这台电脑在私人家庭网络中的地址（不要用公共 Wi-Fi 或虚拟网卡地址）。
- `--device` 是允许使用该网关的设备地址（可重复填写 `--device` 添加更多设备，最多 16 台）。
- `--port` 是在 Proxy Workbench 中打开的固定个人服务器端口（仅限您自己的 TLS、Reality 或 WireGuard 服务器，切勿使用陌生人的服务器）。
- `--ipv4-only` 用于确认设备上已关闭 IPv6。

安全保证：

- 该程序不会改动这台电脑的路由、防火墙规则、系统代理或 ARP，也不会开启数据包转发。“互联网共享”必须保持关闭。
- 按 `Ctrl+C` 停止或程序意外崩溃时，这台电脑的网络设置仍与之前完全相同。
- 如果 VPN 服务器端口停止、变更或不可用，网关会直接停止，不会让设备的网页流量改为直连。

要求与坦诚说明的限制：

- `--host` 上的 53、80 和 443 端口必须空闲（在 macOS 上，绑定 1024 以下的端口需要管理员权限，例如使用 `sudo`）。
- 此模式仅处理 IPv4 HTTP 和带有可见网站名称（SNI）的 HTTPS，不支持 UDP、联机游戏和隐藏 SNI（ECH）。
- 在每台设备上选择 **手动**（或 **静态**）IPv4，保留其原本的 IP 地址和子网掩码，只将 **网关** 和 **DNS** 设为这台电脑的地址（`--host`）。要恢复普通上网，将 IP 和 DNS 改回 **自动** 即可。

## 家庭设备的夜间流量

您可以查看哪台家庭设备在午夜 00:00 到 06:00 之间下载了多少数据以及连向哪里。数据仅在这台电脑的内存中统计，默认关闭，最多保留 24 小时（或到下一个自然日），最多记录 512 行，绝不会写入文件或对外发送。仅在全家网关模式下可用，不适用于电视纯 DNS 模式。

- 在 Mac 或 Windows 上，给上面的 `gateway` 命令加上 `--night`。按 `Ctrl+C` 时会打印统计结果。
- 在 Linux Docker 网关上，以 `python -m proxy_workbench.vpn.home.night --gateway` 启动容器命令，并用 `python -m proxy_workbench.vpn.home.night show` 查看当前统计。

## 服务器停止时及如何切回

设备使用容器期间，容器必须保持运行。在默认封闭模式下，容器从启动那一刻起就会生效拦截（除启动最初的一两秒外）：只要没有 VPN 服务器响应，这些设备的 **IPv4** 流量就会停止，而不会直接流出。在路由器或设备上关闭 IPv6 后，就不会有任何流量直连。

要让设备恢复普通上网，请将其 IP 和 DNS 设置改回 **自动**（在 LG 电视上重新开启 **自动设置**）。

只想让电视保持联网，还是所有设备都联网？请参阅[VPN 断开时电视继续联网](#vpn-断开时电视继续联网)。设置 `PW_VPN_WHEN_DOWN='direct'` 可让所有设备在断线时直连。

全部设置及内部原理：[Docker 部署](../automation/docker.md#home-gateway)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
