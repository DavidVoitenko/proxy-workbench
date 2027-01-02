---
layout: guide
lang: zh-CN
title: "和朋友一起玩 Minecraft"
description: "和朋友一起玩 Minecraft：Java、Bedrock、LAN。让家里的电脑保持开机。使用运营商级 NAT 时可能需要中继。"
entrance: open
order: 34.5
---

# 和朋友一起玩 Minecraft

[English](minecraft-with-friend.md)

如果是局域网世界，请将 51234 换成游戏聊天栏中显示的端口，并在连接前先启动世界。如需连接公共服务器，请参阅 [Minecraft](minecraft.zh-CN.md)。

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## 在应用窗口中操作

最简路径为 **互联网 → 所有方式与设置 → 游戏 → 邀请好友一起玩 Minecraft**：

1. 选择 **Minecraft Java** 或 **Minecraft Bedrock**。如有需要，还可以填写自定义局域网端口（例如 `51234`）以及外网可访问的 WireGuard 地址（`host:port`）。
2. 勾选同意项，然后点击 **创建邀请**。窗口会显示游戏内地址（`10.66.0.1:port`）、`wireguard://` 链接和客户端配置的复制按钮，以及供好友扫描的 WireGuard 二维码（链接本身不会直接显示在屏幕上，因为它包含私钥）。好友会看到这台电脑的地址。
3. 主机配置只保留在这台电脑上。先在防火墙中仅对 `10.66.0.0/24` 网段放行游戏端口，再在 WireGuard 中应用配置。WireGuard 本身不限制端口；如果不加这条规则，好友就能访问这台电脑对网络开放的所有服务。只将链接、二维码或客户端配置私下发给好友。
4. 您可以在 WireGuard 应用中查看好友的连接状态。邀请列表里的 **好友已连接** 仅在对方通过本应用的本地入口连接时才会显示。
5. 玩完后，先在 WireGuard 中关闭隧道，再点击 **关闭访问**。应用会撤销所有 Minecraft 邀请，但不会停止已经在运行的隧道。如果开启了保护模式（紧急断网、始终隐藏我的地址、额外保护或 Tor），这些保护始终优先，会阻止邀请功能。

**WireGuard 隧道独立于本应用运行。** 到期后，或在窗口中关闭访问后，也请在 WireGuard 中关闭隧道或换上新配置：旧配置在删除前仍然有效。其他端口需要靠这台电脑的防火墙关闭，因此请在连接前先设好防火墙。

## 1. WireGuard · UDP 51820

让家里的电脑保持开机且不要休眠。将 HOST 换成外网可访问的 WireGuard 地址。如果网络处于运营商级 NAT 后，可能需要改用现有中继（用 `--relay HOST:PORT` 代替 `--endpoint`）。预览只检查输入内容，不会打开端口，也不会测试地址是否可达。如果不填地址，默认只在这台电脑本地生效。

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

在家里同一台电脑上使用同一个数据文件夹，两分钟内将 CODE 换成预览给出的确认码，按顺序运行下面两条命令。第二条命令等待输入时，粘贴一次性邀请码（默认 15 分钟后失效）。

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

只将生成的客户端配置私下发给另一台设备，并在 WireGuard 中导入。下一条命令生成的主机配置请留在家里的电脑上应用，并在连接前通过防火墙限制访问。这些命令只负责生成文件，WireGuard、路由和端口限制需要单独配置。这种直连不经过当前 VPN；如果与您的保护设置冲突，请不要开启。

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

先关闭隧道，查出设备 ID 并替换 PEER_ID。撤销或到期后，请在 WireGuard 中应用更新后的主机配置，或删除对应设备。此前导入的旧配置在更新前会一直有效。

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Minecraft 服务器拒绝 VPN 或代理](minecraft.zh-CN.md) · [旅行时使用家里的网络](home-exit.zh-CN.md)

遇到问题？请询问 AI，或通过 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 联系项目团队。
