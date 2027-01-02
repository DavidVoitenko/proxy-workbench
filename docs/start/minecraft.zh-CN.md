---
layout: guide
lang: zh-CN
title: "Minecraft 服务器拒绝 VPN 或代理"
description: "在电脑或 Android 上让 Minecraft 直接连接，同时其他应用继续使用 VPN。"
entrance: open
order: 23
---

# Minecraft 服务器拒绝 VPN 或代理

[English](minecraft.md)

开启 VPN 或代理后，Minecraft 多人服务器拒绝了您的连接。

许多多人服务器会屏蔽已知的 VPN 和代理地址，以防止机器人和规避封禁。[Minecraft 帮助](https://help.minecraft.net/hc/en-us)也建议在多人联机失败时检查 VPN、代理、防火墙、NAT 和端口。仅在您同意向游戏服务器显示自己的真实 IP 地址时才添加例外。使用同一个 Java 可执行文件的其他程序也可能绕过 VPN。

## 在电脑上

1. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有应用？[下载应用](https://proxyworkbench.com/download.zh-CN.html)，并[安全地打开](../program/download-warnings.md#if-your-system-warns-about-a-download)。
2. 点击 **所有方式与设置**，然后点击 **选择哪些网站走连接**。
3. 在 Windows 或 Linux 上，找到 **不使用 VPN 的程序**，点击 **选择程序**，同时添加 Minecraft Launcher 以及它启动的游戏或 Java 文件（请参阅[单个程序通过 VPN](one-program.zh-CN.md)）。
4. 如果 Mac 上没有程序选择项，请选择 **除以下网站外的全部**，并输入服务器的域名。这也会覆盖其子域名。
5. 点击 **保存**，重启 Minecraft，然后重新加入服务器。

## 在 Android 手机上

1. 打开 [Workbench VPN](phone-android.zh-CN.md)，点按 **更多**，再点按 **使用 VPN 的应用**。
2. 选择 **除所选应用外的所有应用**，然后关闭 Minecraft 的开关。游戏服务器会看到您的地址。如果 Android 阻止不使用 VPN 的连接，游戏将无法联网。
3. 返回上一页，如有提示请点按 **立即重新连接**，然后重启 Minecraft。

在电脑上，开启 **始终隐藏我的地址** 时例外列表会暂停生效。请始终遵守各服务器关于 VPN 和代理的规定。

## 如果没有成功

- 服务器仍然拒绝连接。请确认您已经添加了启动器所使用的 Java 可执行文件。
- 您所在的网络屏蔽了 Minecraft 本身。不要排除游戏，保持 VPN 开启，启用 **整台电脑**，然后尝试 **另一台服务器** 或[自己的代理](own-proxy.zh-CN.md)。
- 其他多人联机错误。请确认游戏版本与服务器一致，并在 [Minecraft 帮助](https://help.minecraft.net/hc/en-us)查看账户或防火墙排查提示。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
