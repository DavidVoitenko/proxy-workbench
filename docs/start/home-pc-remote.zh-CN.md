---
layout: guide
lang: zh-CN
title: "远程连接家里的电脑"
description: "远程连接家里的电脑：Moonlight、Steam Link、TCP。让家里的电脑保持开机。使用运营商级 NAT 时可能需要中继。"
entrance: open
order: 34.4
---

# 远程连接家里的电脑

[English](home-pc-remote.md)

| 预设 | 允许的端口 | 保持关闭的范围 |
| --- | --- | --- |
| `desktop` | TCP `3389`（或自定义端口，如 VNC 的 `5900`） | 其他所有端口、家庭局域网、互联网 |
| `files` | TCP `22`（或自定义端口，如 SMB 的 `445`） | 其他所有端口、家庭局域网、互联网 |
| `single` | 您指定的一个端口（`tcp`、`udp` 或 `both`） | 其他所有端口、家庭局域网、互联网 |
| `moonlight` | TCP `47984, 47989, 48010`；UDP `47998, 47999, 48000` | 其他所有端口、家庭局域网、互联网 |
| `steam_link` | TCP `27036`；UDP `27031, 27036` | 其他所有端口、家庭局域网、互联网 |

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## 在应用窗口中管理

打开 **互联网 → 所有方式与设置 → 在异地访问家用电脑**（或在 **工具** 页面搜索 **家用电脑**）。

1. **默认关闭。** 在您查看预览并启用访问之前，应用不会创建存储文件，也不会打开任何端口。
2. **选择要开放的内容：** 桌面（`RDP · TCP 3389` 或 `VNC · TCP 5900`）、文件（`SFTP / SSH · TCP 22` 或 `SMB · TCP 445`）、**Moonlight**、**Steam Link**，或一个自定义端口（`TCP`、`UDP` 或两者）。
3. **必须设置有效期。** 有效期须在 1 小时到 30 天（720 小时）之间，否则无法启用访问。到期后应用会撤销该设备，您需要自行将其从 WireGuard 中移除（第 7 步）。
4. **查看预览。** 点击 **查看将要更改的内容**，核对端口、有效期、NAT 说明以及他人能看到的内容（您的网络服务商会看到家庭地址和绕过当前 VPN 的直连连接，而 WireGuard 内部流量仍保持加密），然后点击 **启用访问并获取代码**。
5. **连接您的另一台设备。** 将一次性代码私下发给另一台设备，或点击 **准备 WireGuard 配置**，把 `.conf` 文件（或二维码）导入到另一台设备的 WireGuard 中。您也可以在 **激活已有的一次性代码** 下兑换终端生成的一次性代码。
6. **关闭其他端口并在家里启动隧道。** 点击 **此电脑的配置**。先在这台电脑的防火墙中仅允许 `10.66.0.0/24` 地址访问所选端口，再在 WireGuard 中应用该配置。WireGuard 本身不会限制端口；如果不加这条防火墙规则，另一台设备就能看到这台电脑向网络开放的一切服务。
7. **关闭访问。** **断开连接** 会撤销单个设备，**关闭访问** 会撤销全部设备。正在运行的 WireGuard 隧道并不知道访问已撤销，请手动关闭隧道，或应用新的“此电脑的配置”。有效期届满时也需做同样操作。列表会显示哪些设备正在等待激活以及哪些设备仍在有效期内；WireGuard 本身的连接不会显示在这里，请到 WireGuard 应用中查看。

如果开启了主动保护模式（断网保护、始终隐藏我的地址、双重保护或 Tor），应用会拒绝新建访问并停止自己的会话。您在 WireGuard 中手动启动的隧道，请在 WireGuard 中自行关闭。在运营商 NAT 后面时，外部直连可能会失败；这种情况下请使用您自己的可访问中继（`HOST:PORT`）。

## 通过终端管理

### 1. WireGuard · UDP 51820

让家里的电脑保持开机且不休眠。将 HOST 换成外网可访问的 WireGuard 地址。使用运营商级 NAT（CGNAT）时可能需要现有的中继（用 `--relay HOST:PORT` 代替 `--endpoint`）。预览只检查输入，不会打开端口或测试连通性；不填地址时默认仅限本机。

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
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

[旅行时使用家里的网络](home-exit.zh-CN.md) · [和朋友一起玩 Minecraft](minecraft-with-friend.zh-CN.md)

遇到问题？请询问 AI，或通过 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 联系项目团队。
