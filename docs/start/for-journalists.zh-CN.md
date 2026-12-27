---
layout: guide
lang: zh-CN
title: "给记者的说明"
description: "了解 VPN 能保护什么、不能隐藏什么，以及何时应该改用 Tor Browser。"
entrance: open
order: 4.3
---

# 给记者的说明

[English](for-journalists.md)

如果您与敏感消息来源打交道或需要访问被屏蔽的网站，请了解 VPN 能保护什么、会暴露什么，以及何时需要 Tor。

1. 了解任何 VPN 的局限性。VPN 只是将信任从网络服务商转移给服务器所有者。切勿通过陌生人的免费服务器传输消息来源、草稿、账户或密码（[这安全吗？](is-it-safe.zh-CN.md)）。您的网络服务商仍可能检测到 VPN，而且您登录的任何网站仍然知道您的账户。
2. 日常工作请使用自己的服务器或双跳模式。优先使用[您自己的服务器](own-server.zh-CN.md)。如果不想让任何单个服务器同时看到您的地址和访问的网站，请选择 **双重** 或 **封闭** 保护（电脑上为 **互联网 → 所有方式与设置 → 保护方式：普通、封闭或双重**；Android 上为 **更多 → 保护**；请参阅[双重保护](../vpn/double-protection.md)），并开启带断网保护的 **整台电脑**（[选择哪些流量走 VPN](whole-computer.zh-CN.md)）。
3. 使用 Tor Browser 保护身份或消息来源。即使使用 VPN 或应用中的 **通过 Tor** 路线，普通浏览器仍会暴露 Cookie 和浏览器指纹。请下载官方 [Tor Browser](https://www.torproject.org/download/)，并阅读 [Tor Browser 使用手册](https://tb-manual.torproject.org/)。在更快的方法失效时，Proxy Workbench 也可以配合网桥使用 **通过 Tor**（[Tor 与 WARP](../vpn/tor-and-warp.md)），但网络仍可能注意到您在使用 Tor。
4. 如果 VPN 图标带来风险，请降低手机上的可见度。在 Android 上打开 **更多 → 不显眼的应用**，可改用中性图标和名称（计算器、便签、天气或时钟）、应用锁或 **全部清除**。Android 仍会在系统设置中显示真实名称，连接时状态栏也会显示 VPN 图标。
5. 下载被屏蔽时离线分享应用。请按照步骤通过本地 Wi-Fi 或 U 盘上的加密 `.pwopen` 文件传递（[无网络传递应用](without-internet.zh-CN.md)）。

## 如果出了问题

立即停止发送敏感数据。避免在 GitHub 上公开敏感细节，因为帖子和标星会公开显示在您的账户名旁。如果您在陌生人的服务器上输入了凭据，或看到[证书警告](certificate-error.zh-CN.md)，请按照[这安全吗？](is-it-safe.zh-CN.md)中的恢复步骤操作。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
