---
layout: guide
lang: zh-CN
title: "Roblox 打不开或掉线"
description: "在电脑或 Android 手机上连接 Roblox，并了解 Roblox 规则中关于 VPN 的说明。"
entrance: open
order: 21
---

# Roblox 打不开或掉线

[English](roblox.md)

在您所在的网络中，Roblox 打不开、无法加载游戏或频繁掉线。

## 在电脑上

1. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有应用？[下载应用](https://proxyworkbench.com/download.zh-CN.html)，并[安全地打开](../program/download-warnings.md#if-your-system-warns-about-a-download)。
2. 点击 **连接**，等待显示 **您已连接**。
3. 打开 **所有方式与设置**，开启 **整台电脑**（Roblox 是独立应用，不只是浏览器；请参阅[选择哪些流量走 VPN](whole-computer.zh-CN.md)）。
4. 如果 Roblox 需要其他国家/地区，请点击 **国家** 并选择一个（[选择国家/地区](choose-country.zh-CN.md)）。
5. 启动 Roblox，尝试加入游戏。

## 在 Android 手机上

1. 打开 [Workbench VPN](phone-android.zh-CN.md)，点按 **连接**。确认它是通过服务器连接，而不是 **不使用服务器**。
2. 点按 **更多**，再点按 **游戏和通话**，然后点按 **查找适合游戏的服务器**（或在首页选择 **用途：全部** → **游戏**）。
3. 如果您同意让未勾选的应用直接连接、让网站看到您的真实地址，请在 **仅让游戏使用 VPN** 下勾选 Roblox。请检查其他已勾选的应用，如果出现 **立即重新连接**，请点按它。

## Roblox 规则怎么说

Roblox 会根据包括 IP 地址在内的设备信号自动识别您的账户地区（[Roblox 账户位置说明](https://en.help.roblox.com/hc/en-us/articles/23030386766484-Account-Location)）。连接前，请阅读 [Roblox 使用条款](https://en.help.roblox.com/hc/en-us/articles/115004647846-Roblox-Terms-of-Use)和[社区准则](https://about.roblox.com/community-standards)，因为位置频繁变化可能会触发安全检查或账户限制。免费服务器由陌生人运营：请勿通过它们输入密码或支付信息（[是否安全？](is-it-safe.zh-CN.md)）。

## 如果没有成功

- 延迟高或掉线。VPN 很少能降低延迟，它主要在游戏被屏蔽时起作用。请点击 **另一台服务器**。免费服务器变动频繁，[自己的服务器](own-server.zh-CN.md)或[自己的代理](own-proxy.zh-CN.md)会更稳定。
- 应用显示“已开启，不经过服务器”。请在 **国家** 中选择一个国家/地区，或开启 **始终隐藏我的地址**，让应用跳过不经过服务器的方式。
- 只有浏览器在走 VPN。请检查 **整台电脑** 是否已开启，以及您是否确认了系统权限提示。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
