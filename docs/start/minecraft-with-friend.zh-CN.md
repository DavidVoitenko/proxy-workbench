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

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## 1. WireGuard · UDP 51820

让家里的电脑保持开机。将 HOST 换成外网可访问的地址。预览不会打开端口。使用运营商级 NAT 时可能需要中继。

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

在同一台电脑上，两分钟内将 CODE 换成确认码。第二条命令等待输入时，粘贴一次性邀请。

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

只将客户端配置私下传到另一台设备。下一条命令生成的配置在家里应用。两端都要设置 WireGuard 和防火墙。直连流量不经过 VPN。

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

关闭隧道。将 PEER_ID 换成设备 ID。撤销或到期后，在家里的电脑上应用新配置。

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Minecraft 服务器拒绝 VPN 或代理](minecraft.zh-CN.md) · [旅行时使用家里的网络](home-exit.zh-CN.md)

遇到问题？请询问 AI，或通过 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 联系项目团队。
