---
layout: guide
lang: zh-CN
title: "连接自己的服务器"
description: "粘贴自己服务器的链接（VLESS、Shadowsocks、Trojan 等），然后连接。"
entrance: expert
order: 30
---

# 连接自己的服务器

[English](i-have-a-key.md)

开始使用时不需要这些功能：[点一个按钮](connect.zh-CN.md)就能自动查找免费服务器。您买了 VPN？请使用该 VPN 的应用。本页适合自己运行服务器的人。

服务器会给您一个链接，开头可能是 `vless://`、`vmess://`、`ss://`、`trojan://`、`hysteria2://`、`tuic://`、`anytls://` 或 `wireguard://`。以 `https://` 开头的链接可以一次提供多个服务器。还没有服务器？[应用可以帮您设置](own-server.zh-CN.md)。

**需要的按钮：检查并连接**

## 操作步骤

1. 从第一个字符到最后一个字符，复制整行内容。
2. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有应用？[下载应用](https://proxyworkbench.com/download.zh-CN.html)，并[安全地打开](../program/download-warnings.md#if-your-system-warns-about-a-download)。
3. 点击 **我有自己的代理** 并粘贴链接。输入框也接受服务器链接，应用会告诉您识别出了什么。
4. 点击 **检查并连接**。
5. 看到 **您已连接** 后，打开之前打不开的网站。

<img src="../assets/screenshots/open/own-server-added.webp" alt="已粘贴链接的输入框和“检查并连接”按钮" width="440">

**请留意。** 服务器托管商能看到服务器流量的去向。拿到这个链接就能使用您的服务器，请自己保管好，不要转发给别人。

## 添加多个服务器

- 想加多少个都可以。应用会先用速度最快的，失效时再换下一个。
- 您自己的服务器总是排在免费服务器前面。
- 如果服务器提供剩余流量和到期时间，`https://` 链接也会显示这些信息。
- 想把服务器传到手机？请看 [Android](phone-android.zh-CN.md) 和 [iPhone](phone-iphone.zh-CN.md)。

## 如果没有成功

- **应用认不出这行内容。** 可能少复制了一部分，请重新复制。
- **拿到的是文件或二维码图片。** 在 Android 手机上点按 **更多**，再点按 **自己的服务器或代理** 和 **扫描二维码**。在电脑上打开 **读取服务器二维码**，选择一张不超过 8 MB 且不超过 1600 万像素的 PNG、JPEG 或 WebP 图片，或点击 **使用摄像头**。点击 **停止读取** 可关闭摄像头。继续前请先核对输入框中的链接。文件名以 `.pwopen` 结尾的文件也能在同一处打开：手机上点按 **打开文件**；电脑上点击 **还有哪些可用**，再点击 **打开文件**。
- **没有服务器响应。** 服务器可能关机了，或在您这里被屏蔽。请到服务器托管商的控制面板检查，或[重新设置](own-server.zh-CN.md)。
- **服务器拒绝连接。** 链接已过期。请从服务器获取新链接。
- **您的代理带用户名和密码。** 请看[自己的代理](own-proxy.zh-CN.md)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
