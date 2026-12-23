---
layout: guide
lang: zh-CN
title: "通过自己的代理连接"
description: "粘贴卖家发来的信息，应用会检查代理并尝试连接。"
entrance: open
order: 4
---

# 通过自己的代理连接

[English](own-proxy.md)

您买了代理：卖家发给您地址、端口、用户名和密码。无需整理卖家发来的内容：应用可以读取一行地址、一张表格、写有“Login: … Password: …”的邮件，也能读取 Telegram 链接。

**需要的按钮：检查并连接**

## 在电脑上

1. 复制卖家发来的全部内容。
2. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有安装应用？请先[下载](https://davidvoitenko.github.io/proxy-workbench/download.zh-CN.html)，再[按说明安全地打开它](../program/download-warnings.md#if-your-system-warns-about-a-download)。
3. 点击 **我有自己的代理**，然后粘贴内容。
4. 点击 **检查并连接**。应用会识别代理类型，检查能否通过它打开网站，然后尝试连接。
5. 看到 **您已连接** 后，查看显示的国家。如果和卖家承诺的不一样，应用会告诉您。

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="卖家发来的信息已填入输入框，下方是“检查并连接”按钮" width="440">

## 在手机上

- <b>Android：</b>打开 [Workbench VPN](phone-android.zh-CN.md)，点按 **更多**，再点按 **我的代理**。粘贴那一行内容，然后点按 **检查并连接**。
- <b>iPhone：</b>先在电脑上添加代理，再[用二维码传到手机](phone-iphone.zh-CN.md#3-使用自己的代理)。

## 使用一个或多个代理

- <b>多个代理：</b>每行粘贴一个。应用会选速度最快的，失效时再换下一个。如果您允许使用免费服务器，而自己的代理都没有响应，应用会改用其中一个免费服务器。
- <b>始终使用同一个地址：</b>打开 **所有方式与设置 → 适合有经验的用户 → 我的服务器**，然后点按某个代理旁的 **使用**。应用之后会一直使用它。
- <b>每次连接都换一个地址：</b>这种方式给程序使用，不适用于浏览器。请看[给程序使用的单一地址](one-address.zh-CN.md)。
- <b>在您的网站上检查长列表：</b>请看[检查自己的列表](check-my-list.zh-CN.md)。

<b>请留意：</b>代理卖家能看到您访问了哪些网站。普通代理也不会向当前网络隐藏这些记录。

## 如果没有成功

- **“用户名或密码错误”。** 重新复制一遍。有些卖家只允许您从账号里指定的地址连接。
- **代理没有响应。** 登录卖家账号，确认服务已付款并开启。
- **应用询问代理类型。** 在卖家发来的信息中找 HTTP、HTTPS 或 SOCKS5，然后选择对应类型。
- **SOCKS4。** VPN 不能使用这种较旧的类型。请向卖家索要 SOCKS5。
- **网站拒绝这个地址。** 许多人可能共用同一个代理。请向卖家换一个地址。

没有成功？请询问 AI，或写信给[项目支持](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
