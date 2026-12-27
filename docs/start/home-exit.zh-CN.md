---
layout: guide
lang: zh-CN
title: "旅行时使用家里的网络"
description: "让家里的电脑保持开机。将 HOST 换成外网可访问的地址。预览不会打开端口。使用运营商级 NAT 时可能需要中继。"
entrance: open
order: 34.3
---

# 旅行时使用家里的网络

[English](home-exit.md)

IPv4 流量经过家里的网络，IPv6 可能直接联网。请在家里设置转发、NAT 和 DNS。

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

让家里的电脑保持开机。将 HOST 换成外网可访问的地址。预览不会打开端口。使用运营商级 NAT 时可能需要中继。

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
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

[全家共享 VPN：游戏机、电视、iPhone](home-gateway.zh-CN.md) · [设置自己的服务器](own-server.zh-CN.md)

遇到问题？请询问 AI，或通过 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 联系项目团队。
