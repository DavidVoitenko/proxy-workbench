---
layout: guide
lang: zh-CN
title: "免注册免费 Linux VPN（AppImage 与命令行）"
description: "通过 AppImage、一条命令安装或命令行在 Linux 上运行 Proxy Workbench，支持按应用分流和无界面服务器。"
entrance: open
order: 64
---

# 免注册免费 Linux VPN（AppImage 与命令行）

[English](free-vpn-linux.md)

Proxy Workbench 是一款适用于 Linux 桌面和服务器的免费开源 VPN（AGPL-3.0-only），无需账号、无广告。通过 AppImage、一键安装命令或终端 CLI，您可以让浏览器、单个程序或整台设备走连接。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.zh-CN.html">下载 Proxy Workbench</a></p>

## 如何在 Linux 上安装并连接

1. 从[下载页面](https://proxyworkbench.com/download.zh-CN.html)下载 Linux AppImage，并用 `sha256sum 'FILE'` 校验。也可以用一条命令安装：`curl -fsSL https://proxyworkbench.com/install.sh | sh`（[详情](connect.zh-CN.md#one-command)）。
2. 如果直接使用 AppImage，运行 `chmod u+x 'FILE'` 后启动。应用会在浏览器中打开。
3. 在左侧选择 **互联网**，点击 **连接**。
4. 阅读首次关于免费服务器的提示，选择 **明白，连接**，或选择 **仅不使用他人的服务器** 来跳过它们。
5. 对于终端工具和忽略系统代理的应用，开启[**整台电脑**](whole-computer.zh-CN.md)，并确认 `polkit`/`pkexec` 提示。

免费服务器由陌生人运行，请勿在上面输入密码、银行信息或工作密钥（[它安全吗？](is-it-safe.zh-CN.md)）。如果您更喜欢带窗口的 WireGuard 客户端，请参阅[Linux 带窗口使用 WireGuard](wireguard-linux-window.zh-CN.md)。

## 它能在没有界面的 Linux 服务器上运行吗？

可以。内核为 5.12 或更高版本时，运行 `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` 可将整台服务器通过您的地址路由，并保持 SSH 端口可达。完整步骤与 `systemd` 设置见[让整台 Linux 走同一地址](linux-whole-system.zh-CN.md)。

## 能只让一个 Linux 程序走 VPN 吗？

可以。在桌面应用中，于 **选择哪些网站走连接 → 程序** 下选择 **仅这些程序走 VPN**，并开启 **整台电脑**。在终端中，传入 `--device --only-app /path/to/program`（[详情](whole-computer.zh-CN.md#只让部分程序通过连接)）。

## 如何干净地卸载 Proxy Workbench？

运行 `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall`，程序会在恢复系统代理设置后移除自身，同时保留您的数据。如需手动清理，请参阅[移除应用](remove-the-app.zh-CN.md)。

## 如果还是不行

- **看不到“整台电脑”开关。** 安装 `polkit`（部分发行版为 `pkexec`），然后重启应用。
- **另一个 VPN（WireGuard、Tailscale）正在运行。** `--device` 不会覆盖现有连接；请先断开它，或改用仅浏览器模式。
- **AppImage 无法启动。** 检查是否执行了 `chmod u+x 'FILE'` 以及系统是否支持 FUSE，或改用终端 CLI。
- **免费服务器经常断线。** 对于日常服务器或工作机器，[自己的服务器](own-server.zh-CN.md)更稳定。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
