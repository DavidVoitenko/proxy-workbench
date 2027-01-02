---
layout: guide
lang: zh-CN
title: "酒店、咖啡馆或机场 Wi-Fi"
description: "先在 Wi-Fi 登录页面完成登录，再让 Proxy Workbench 自动连接。"
entrance: open
order: 36
---

# 酒店、咖啡馆或机场 Wi-Fi

[English](hotel-wifi.md)

酒店、咖啡馆或机场的 Wi-Fi 会要求先在专属页面上登录，而 VPN 可能会挡住这个页面，或者在连接时卡住。

1. 先连上酒店或咖啡馆的 Wi-Fi，再打开 Proxy Workbench。在电脑上打开 **互联网 → 连接**；在 Android 上点按 **连接**。
2. 当应用提示当前网络需要先登录时：在电脑上用浏览器打开任意普通网站，让 Wi-Fi 登录页面弹出来。在 Android 上点按 **打开登录页面**（或 **登录**）：只有这个登录页面会绕过 VPN，其他应用仍受保护。
3. 完成登录（输入房间号、访问码或点击同意按钮），然后关闭登录页面。
4. 等待几秒。电脑上的搜索会自动继续（应用最多等待 30 分钟）。Android 登录后也会自动开始搜索。
5. 以后出行时，在电脑上打开 **所有方式与设置 → 选择哪些网站走连接 → 陌生网络**，用 **这是我的网络** 标记家里的 Wi-Fi，并勾选 **在我未标记为自己网络的网络中开启 VPN**。连入新网络的最初几秒仍不经过 VPN。

如果开启了 **始终隐藏我的地址**、**双重** 保护或 Tor，在连接成功前网络会保持断开。请先点击 **断开连接**，在 Wi-Fi 页面完成登录，再重新点击 **连接**（[连接控制说明](../vpn/connection-control.md)）。

在公共 Wi-Fi 上，不要通过陌生人的免费服务器输入密码或打开银行网站（[使用 VPN 安全吗？](is-it-safe.zh-CN.md)）。

## 如果还是不行

- **登录页面打不开。** 点击 **断开连接**，在浏览器中打开普通网站以触发登录页面，完成登录后再点击 **连接**。
- **登录后还是连不上。** 稍等片刻后点击 **重试**，或者检查酒店 Wi-Fi 是否屏蔽了 VPN 端口（[已连接，但什么都打不开](connected-but-nothing-opens.zh-CN.md)）。
- **应用没有提示继续连接。** 登录时请让 Proxy Workbench 保持打开。如果它仍没有动静，请手动点击 **连接**。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
