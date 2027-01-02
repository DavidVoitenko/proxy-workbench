---
layout: guide
lang: zh-CN
title: "Signal 消息、通话与 TLS 代理"
description: "通过 VPN 连接 Signal、打开代理链接，或在 Linux 上启动您自己的 Signal TLS 代理。"
entrance: open
order: 31
---

# Signal 消息、通话与 TLS 代理

[English](signal.md)

在您的网络中，Signal 无法发送消息，或者无法接通语音和视频通话。

## 操作步骤

1. 如果您的设备上有此选项，请先尝试 Signal 内置的审查规避功能（Signal Settings → Privacy → Advanced → Censorship circumvention）。
2. 在电脑上打开 Proxy Workbench，选择 **互联网**，点击 **连接**，再开启 **整台电脑**（[选择走 VPN 的内容](whole-computer.zh-CN.md)），让 Signal Desktop 和 UDP 通话流量通过 VPN。
3. 在手机上，打开可信任的人发来的 Signal 代理链接（`https://signal.tube/#...`），并在 Signal 中确认（[Signal 代理帮助](https://support.signal.org/hc/articles/360056058012-Proxy-Support)）。

## 运行您自己的 Signal 代理

1. 您需要在 Linux 上安装 Docker、准备一个指向该服务器的域名，并在 `/etc/letsencrypt/live/` 中已有该域名的证书。请使用 TCP 443 端口空闲的地址。任何能访问该端口的人都可以用它作为 Signal 代理。
2. 将下面命令中的两个示例替换为您服务器的 IPv4 地址和域名，然后在服务器终端中运行。

   ```sh
   proxy-workbench chat-proxy signal --host 192.168.40.3 --domain relay.example.org --confirm
   ```

3. 查看计划后输入 `yes` 启动。不加 `--confirm` 时只会显示计划。用手机扫描二维码或打开终端中显示的链接，在 Signal 中确认。请私下分享该链接。
4. 使用完毕后，在 Signal 中关闭代理，并在终端中加上 `--stop` 运行显示的命令。证书续期请参见[服务器指南](../gateway/whatsapp-proxy.md)，官方安装步骤请参见 [Signal 官方项目](https://github.com/signalapp/Signal-TLS-Proxy)。

## 在 Android 手机上

1. 打开 [Workbench VPN](phone-android.zh-CN.md)，点按 **用途：全部**，选择 **通话**。
2. 点按 **连接**。如果语音质量不稳定，请查看 **更多** → **游戏和通话**。

Signal 会对消息和通话进行端到端加密，因此代理或 VPN 服务器看不到消息内容，不过代理能看到您的 IP 地址。Signal 通话需要 TCP 443 端口；如果允许 UDP（群组通话还需 3478 和 10000 端口），效果最好（[Signal 支持](https://support.signal.org/hc/articles/360056058012-Proxy-Support)）。

## 如果还是不行

- 消息能发，但无法通话。服务器可能拦截了 UDP。在电脑上点击 **另一台服务器**，或在 Android 上查看 **游戏和通话**。
- Signal Desktop 一直离线。请确认已开启 **整台电脑**。
- TLS 代理链接无法连接。请联系提供链接的人确认，或改用 VPN。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
