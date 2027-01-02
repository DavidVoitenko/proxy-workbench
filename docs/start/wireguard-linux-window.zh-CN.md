---
layout: guide
lang: zh-CN
title: "在 Linux 上通过窗口使用 WireGuard"
description: "在 Linux 的 Proxy Workbench 窗口中连接您的 WireGuard 或 AmneziaWG .conf 文件。"
entrance: expert
order: 37
---

# 在 Linux 上通过窗口使用 WireGuard

[English](wireguard-linux-window.md)

您在 Linux 上有一个 WireGuard `.conf` 文件，希望通过 Proxy Workbench 窗口连接，而不是手动运行 `wg-quick`。

Proxy Workbench 支持直接在窗口中打开 `.conf` 文件：在 **互联网** 标签页点击 **我有 .conf 文件**（同时支持 WireGuard 和 AmneziaWG），也可以直接粘贴文本，或在 NetworkManager 中注册临时配置。

1. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有应用？请先[下载应用](https://proxyworkbench.com/download.zh-CN.html)，再[按说明安全地打开](../program/download-warnings.md#if-your-system-warns-about-a-download)。
2. 点击 **我有 .conf 文件**，然后选择您的 `.conf` 文件，或将文件拖入框中。
3. 核对国家/地区（离线识别或从文件名识别时显示）和服务器地址。这台服务器的所有者会看到您打开的网站。密钥会保持隐藏，绝不会写入日志。如果文件有误，应用会用通俗易懂的语言说明原因。
4. 点击 **连接** 保存服务器并按常规流程连接，或点击 **仅添加** 先保存到列表中备用。
5. 等待显示 **您已连接**。如果想让浏览器以外的应用也走 WireGuard，请打开 **所有方式与设置** 并开启 **整台电脑**（参阅[选择哪些连接通过 VPN](whole-computer.zh-CN.md)）。
6. 想恢复正常上网时，点击 **断开连接**。

如果您更习惯手动粘贴文本，请打开 **我有自己的代理**，粘贴文件内容（同时包含 `[Interface]` 和 `[Peer]`），然后点击 **检查并连接**。也可以在终端中运行 `proxy-workbench unblock add --file tunnel.conf` 一次性读取该文件。

## 原生 NetworkManager 模式（无需粘贴密钥）

如果您希望由 Linux NetworkManager 管理隧道，而不想把密钥粘贴到文本框中，请使用 `PROXY_WORKBENCH_HOST_VPN=1` 启动桌面端（需要 NetworkManager、`nmcli`、支持 JSON 的 `busctl` 和 PyGObject）。关闭网关的局域网访问，打开 **网关 → 临时 WireGuard**，输入 `.conf` 文件的完整路径（权限需为 `0400` 或 `0600`），然后依次点击 **检查注册信息 → 注册配置** 和 **检查连接 → 连接 VPN**。完整要求见 [WireGuard 配置指南](../vpn/wireguard-profile.md)（俄语）。

## 如果还是不行

- **无法识别粘贴的内容。** 请确保已完整复制 `[Interface]`（`PrivateKey`、`Address`）和 `[Peer]`（`PublicKey`、`Endpoint`）两部分。
- **Linux 上看不到“整台电脑”。** 请安装 `polkit`（`pkexec`），然后重启 Proxy Workbench。
- **“临时 WireGuard”拒绝该文件。** 请运行 `chmod 600 file.conf`，关闭网关局域网访问，并删除 `PreUp`/`PostUp` 命令或 AmneziaWG 字段。对于 AmneziaWG，请使用上面的 **互联网** 标签页步骤。
- **保护好密钥。** 切勿在聊天或公开报告中发送 `.conf` 文件或其密钥。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
