---
layout: guide
lang: zh-CN
title: "适合有经验的用户：连接自己的服务器"
description: "粘贴自己的服务器、VLESS、Shadowsocks、Trojan 等链接，然后连接。"
entrance: expert
order: 30
---

# 适合有经验的用户：连接自己的服务器

[English](i-have-a-key.md)

开始使用时不需要这些功能：[点一个按钮](connect.zh-CN.md)就能自动查找免费服务器。您买了 VPN？请使用该 VPN 的应用。本页适合自己运行服务器的人。

服务器会给您一个链接，开头可能是 `vless://`、`vmess://`、`ss://`、`trojan://`、`hysteria2://`、`tuic://`、`anytls://` 或 `wireguard://`。以 `https://` 开头的链接可以一次带来好几个服务器。还没有服务器？[应用可以帮您设置](own-server.zh-CN.md)。

**需要的按钮：检查并连接**

## 操作步骤

1. 从第一个字符到最后一个字符，复制整行内容。
2. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有应用？[下载应用](https://davidvoitenko.github.io/proxy-workbench/download.zh-CN.html)，并[安全地打开](../program/download-warnings.md#if-your-system-warns-about-a-download)。
3. 点击 **我有自己的代理**。打开的输入框也可以填写服务器链接。
4. 粘贴链接。应用会告诉您它识别出了什么。
5. 点击 **检查并连接**。第一次使用时，应用还会下载一个缺少的组件，大约 20 MB。
6. 看到 **您已连接** 后，打开之前打不开的网站。

<img src="../assets/screenshots/open/own-server-added.webp" alt="已粘贴链接的输入框和“检查并连接”按钮" width="440">

<b>请留意。</b>服务器托管公司能看到服务器流量的去向。这个链接可以打开您的服务器，请妥善保管，不要转发给别人。

## 添加多个服务器

- 想加多少个都可以。应用会先用速度最快的，失效时再换下一个。
- 您自己的服务器总是排在免费服务器前面。
- 如果服务器提供剩余流量和到期时间，`https://` 链接也会显示这些信息。
- 想把服务器传到手机？请看 [Android](phone-android.zh-CN.md) 和 [iPhone](phone-iphone.zh-CN.md)。

## 如果没有成功

- **应用认不出这行内容。** 可能少复制了一部分，请重新复制。
- **对方发来的是文件或二维码图片。** 在 Android 手机上点击 **更多**，再点击 **我的代理** 和 **扫描二维码**。在电脑上，将链接作为文字粘贴进去。文件名以 `.pwopen` 结尾的文件也能在同一处打开：点击 **还有哪些可用**，再点击 **打开文件**。
- **没有服务器响应。** 服务器可能关机了，或在您这里被屏蔽。请到主机服务商的控制面板检查，或[重新设置](own-server.zh-CN.md)。
- **服务器拒绝连接。** 链接已过期。请从服务器获取新链接。
- **您的代理带用户名和密码。** 请看[自己的代理](own-proxy.zh-CN.md)。

没有成功？请询问 AI，或写信给[项目支持](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
