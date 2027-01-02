---
layout: guide
lang: zh-CN
title: "旅行时使用家里的网络"
description: "旅行时使用家里的网络。IPv4 流量经过家里的网络，IPv6 可能直接联网。请在家里设置转发、NAT 和 DNS。"
entrance: open
order: 34.3
---

# 旅行时使用家里的网络

[English](home-exit.md)

外出旅行时，您可能希望网站看到的是家里的网络，而不是酒店的 Wi-Fi。[全家共享 VPN 指南](home-gateway.zh-CN.md)介绍的是在家里使用的设备；本页介绍的是出门在外时，让笔记本电脑或手机经由家里的电脑上网。

这里的所有功能默认都是关闭的，只有在您查看预览并确认后才会开启。

## 在应用窗口中设置

这里不需要命令行、管理员权限或 WireGuard。应用会在路由器上打开一个端口，为您的每台设备分配专属连接码，并显示当前谁已连接。

您需要一台一直开机且不休眠的家用电脑，以及随身携带的手机或笔记本电脑。请在出门前于家里完成设置。

1. 打开 **互联网 → 所有方式与设置 → 适合有经验的用户 → 旅行时通过自己家上网**。
2. 点击 **检查我家的网络**。应用会向路由器和服务器 `stun.cloudflare.com` 询问您家的地址。检查不会打开任何端口。如果已开启整台电脑的 VPN，请先关闭它。
3. 如果可以从外部访问您家，给设备起个名字并点击 **查看将要更改的内容**。应用会显示端口，随后点击 **开启**。
4. 屏幕会出现一个二维码。手机上请用 Workbench VPN 或其他支持 VLESS 的 VPN 应用扫描它。笔记本电脑请点击 **复制邀请**，并在 Proxy Workbench 中作为自己的密钥添加。
5. 出发前先测试一下：关闭手机的 Wi-Fi，用移动网络连接。窗口中会显示“已从外部验证”。

每增加一台设备，点击 **添加设备** 即可。您自己的设备没有流量和时间限制。同一个连接码最多只能同时从两个地址连接。

列表会显示哪些设备在线、上次在线时间以及已传输的流量。应用不会显示也不会记录您访问了哪些网站。如果手机丢了，点击它旁边的 **移除**，对应的连接码会立即失效。点击 **关闭** 会断开所有设备并关闭路由器上的端口，连接码会保留供下次使用。

如果担心停电，可以勾选 **应用启动时自动开启**。重启后应用会等待网络和路由器就绪，然后自动重新打开入口。应用本身也需要在设置中开启随电脑自动启动。

### 别人会看到什么

- 网站看到的是您家的地址。您的设备在网上做的一切，看起来都像是在家里进行的。
- 您的设备无法进入家庭网络、路由器或这台电脑。邮件端口 25 是关闭的。
- 流量会经过家庭宽带运营商两次：先回到家里，再发往目标网站。速度受限于家里宽带的上传速度。

### 无法从外部访问家里时

| 检查结果 | 含义 | 处理方法 |
| --- | --- | --- |
| 路由器不会自动打开端口 | 路由器中的 UPnP 和 NAT-PMP 已关闭 | 开启其中一项后重新检查，或按下方说明手动打开端口 |
| 运营商让许多家庭共用一个地址（CGNAT） | 运营商没有给您分配独立的公网 IPv4 地址 | 向运营商申请公网 IPv4 地址 |
| 双重 NAT | 您的路由器接在另一台路由器或运营商调制解调器后面 | 将外层设备切换为桥接模式，或在两台设备上都打开端口 |
| 仅支持 IPv6 的网络 | 无法通过 IPv4 访问您家，但可通过 IPv6 访问 | 可以开启，但没有 IPv6 的网络（例如很多酒店 Wi-Fi）无法连接 |

要手动打开端口，请在路由器管理页面找到“端口转发”（Port forwarding），为应用显示的电脑地址填写应用给出的端口号（TCP 和 UDP 都要开，外部和内部端口相同），然后回到窗口勾选 **我已在路由器上手动打开端口**。在同一个路由器页面中，把互联网地址（WAN）与窗口中显示的地址对比：如果两者不同，说明家里位于运营商的内网地址后面，手动开端口也没有用。

如果无法改动网络，还有两种办法可用：[Tailscale](#方法-2tailscale-出口节点) 能自动穿过这类网络；[自己的服务器](buy-own-vpn.zh-CN.md)不依赖家庭网络，但网站看到的是服务器地址，而不是您家的地址。

### 家里的地址发生变化时

运营商可能会更换您家的地址，届时旧连接码会失效，设备列表会提示重新获取。在旅途中很难处理这种情况，因此建议提前在路由器上设置会跟随地址变化的域名（DDNS），并在开启出口前将它填入 **您家的互联网域名（DDNS），如果有的话**。

## 方法 1：使用 WireGuard 命令

您可以通过内置的两种方式在旅行时借用家里电脑的网络：

旅行设备的 IPv4 流量会经过家里的电脑。请先在家里配置好转发、NAT 和 DNS。IPv6 仍可能直接联网。关闭隧道即可恢复常规网络。

`0.0.0.0/0` · DNS `10.66.0.1`

### 1. WireGuard · UDP 51820

让家里的电脑保持开机且不休眠。将 HOST 换成外网可访问的 WireGuard 地址。使用运营商级 NAT（CGNAT）时可能需要现有的中继（用 `--relay HOST:PORT` 代替 `--endpoint`）。预览只检查输入，不会打开端口或测试连通性；不填地址时默认仅限本机。

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
```

### 2. CODE → WireGuard

在同一台家用电脑上使用同一数据文件夹，两分钟内将 CODE 换成预览给出的确认码，按顺序运行下面两条命令。第二条命令等待输入时，粘贴一次性邀请票据（默认 15 分钟后过期）。

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

仅将生成的客户端配置私下传到另一台设备，并导入到 WireGuard 中。下一条命令生成的主机配置请保留在家用电脑上，在连接前应用它并用防火墙限制访问。这些命令只负责生成文件；WireGuard、路由和端口限制需要单独配置。此直连流量不经过当前 VPN；如果这与您的保护设置冲突，请保持关闭。

```sh
proxy-workbench peers wg-host
```

### 3. PEER_ID

关闭隧道，查到设备 ID 并替换 PEER_ID。撤销或到期后，请在家用电脑上应用更新后的主机配置，或在 WireGuard 中移除该对等端。更新前，之前导入的副本仍会保持有效。

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

## 方法 2：Tailscale 出口节点

如果您已经在自己的设备上使用 Tailscale，它可以自动处理 NAT 穿透，无需改动路由器：

1. 在家用电脑上安装 Tailscale，并登录您的个人账号。
2. 在家用电脑的 Tailscale 设置中开启 **Advertise exit node**（Linux 上可运行 `tailscale set --advertise-exit-node`）。
3. 在 Tailscale 管理控制台中批准这台家用电脑作为出口节点。如果您希望在 Linux 上由 Workbench 管理它，请保持其为个人节点且不加标签（untagged）。
4. 在旅行设备上：
   - **安装有 Proxy Workbench 的 Linux：** 请参阅[使用个人 Tailscale 出口节点](../gateway/tailnet-exit.md)，或依次运行 `proxy-workbench tailnet-exit list`、`preview`、`apply --confirm`。也可以在桌面端打开 **网关 → 通过 Tailscale 使用家庭出口**。
   - **Windows、macOS、Android、iPhone：** 打开 Tailscale 应用，选择 **Exit Node**，再选中您的家用电脑。
5. 使用完毕后，在 Tailscale 中关闭该出口节点（或在 Linux 上运行 `proxy-workbench tailnet-exit clear --node <NODE_ID> --confirm`）。

[全家共享 VPN：游戏机、电视、iPhone](home-gateway.zh-CN.md) · [设置自己的服务器](own-server.zh-CN.md)

遇到问题？请询问 AI，或通过 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 联系项目团队。
