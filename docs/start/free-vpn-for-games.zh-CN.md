---
layout: guide
lang: zh-CN
title: "免费游戏 VPN：电脑、Android 和主机"
description: "当游戏或其服务器在电脑、Android 或主机上被屏蔽时使用 Proxy Workbench，并如实说明延迟、UDP 与游戏规则限制。"
entrance: open
order: 67
---

# 免费游戏 VPN：电脑、Android 和主机

[English](free-vpn-for-games.md)

Proxy Workbench 免费且无需注册，可在 Windows、macOS、Linux 和 Android 上帮助打开被屏蔽的游戏或匹配服务器。VPN 很少能降低延迟，它主要适用于游戏或其服务器在您的网络中被屏蔽的情况。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.zh-CN.html">下载 Proxy Workbench</a></p>

## 如何为游戏连接 VPN

1. 从[下载页面](https://proxyworkbench.com/download.zh-CN.html)下载并打开电脑版 Proxy Workbench 或 Android 版 **Workbench VPN**。
2. 点击 **连接**，确认它使用的是服务器，而不是 **已开启，不经过服务器**（必要时请选择国家或开启 **始终隐藏我的地址**）。
3. 在电脑上，开启[**整台电脑**](whole-computer.zh-CN.md)，让游戏启动器和 UDP 流量也经过服务器。在 Windows 和 Linux 上，您还可以选择 **仅这些程序走 VPN**（[详情](one-program.zh-CN.md)）。
4. 在 Android 上，点按 **用途：全部 → 游戏**，然后打开 **更多 → 游戏和通话 → 查找适合游戏的服务器**，寻找延迟更低的 UDP 服务器（[Android 指南](phone-android.zh-CN.md)）。也可以按需开启 **仅让游戏使用 VPN**。
5. 在 **国家** 中选择较近的国家，启动游戏，对局期间尽量不要切换服务器。

具体游戏指南：[Roblox](roblox.zh-CN.md)、[PUBG Mobile 与 Free Fire](pubg-free-fire.zh-CN.md)、[Minecraft](minecraft.zh-CN.md)。免费服务器由陌生人运行，切勿通过它们输入密码或付款信息（[它安全吗？](is-it-safe.zh-CN.md)）。

## 免费 VPN 会降低延迟吗？

通常不会。流量多经过一台服务器会增加距离，因此延迟往往保持不变或升高。它适合网络屏蔽了游戏或匹配服务器的情况。如果游戏没有被屏蔽，不用 VPN 通常延迟更低。

## 使用 VPN 会导致游戏账号受限吗？

部分游戏禁止绕过限制，或会标记共享 VPN 地址带来的频繁 IP 与地区变化。请先查看游戏条款，不要在对局途中切换国家，使用 VPN 的风险需自行承担。

## PlayStation、Xbox 或 Nintendo Switch 怎么连接？

主机无法直接运行 Proxy Workbench。请通过 Windows、Mac 或 Linux 电脑共享 VPN，或使用 Android 手机（**更多 → 共享 VPN**），也可以使用路由器（[主机指南](tv-console-router.zh-CN.md)、[PlayStation](playstation.zh-CN.md)、[Nintendo Switch](nintendo-switch.zh-CN.md)、[Xbox](xbox.zh-CN.md)）。

## 如果还是不行

- **“通话和游戏可能无法使用。”** 该服务器不能稳定转发 UDP。请点按 **查找适合游戏的服务器**（Android）或换一个较近的国家。
- **应用显示“已开启，不经过服务器”。** 请在 **国家** 中选择一个国家，或勾选 **始终隐藏我的地址**，以跳过不经过服务器的方式。
- **长时间对局途中掉线。** 免费公共服务器变动频繁；打排位时使用[自己的服务器](own-server.zh-CN.md)会更稳定。
- **未屏蔽的游戏延迟很高。** 点击 **断开连接**，并关闭后台下载。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
