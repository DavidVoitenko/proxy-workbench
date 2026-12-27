---
layout: guide
lang: zh-CN
title: "通过自己的代理连接"
description: "粘贴卖家发来的信息，应用会检查代理并尝试连接。"
entrance: open
order: 10
---

# 通过自己的代理连接

[English](own-proxy.md)

您买了代理，想让电脑或手机通过它上网，就像通过 VPN 上网一样。无需重新抄写任何内容：应用可以读取一行地址、一张表格、写有“Login: … Password: …”的邮件，也能读取 Telegram 链接。

**需要的按钮：检查并连接**

## 在电脑上

1. 复制卖家发来的全部内容。
2. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有安装应用？请先[下载](https://proxyworkbench.com/download.zh-CN.html)，再[按说明安全地打开它](../program/download-warnings.md#if-your-system-warns-about-a-download)。
3. 点击 **我有自己的代理**，然后把复制的内容粘贴到输入框中。
4. 点击 **检查并连接**。应用会识别代理类型，检查能否通过它打开网站，然后尝试连接。
5. 看到 **您已连接** 后，查看显示的国家。如果卖家说的是一个国家，但网站看到的是另一个，应用会告诉您。

<img src="../assets/screenshots/open/own-proxy-checked.zh-CN.webp" alt="卖家发来的信息已填入输入框，下方是“检查并连接”按钮" width="440">

## 在手机上

- **Android**：打开 [Workbench VPN](phone-android.zh-CN.md)，点按 **更多**，再点按 **自己的服务器或代理**。粘贴那一行内容，然后点按 **检查并连接**。
- **iPhone**：先在电脑上添加代理，再[用二维码传到手机](phone-iphone.zh-CN.md#3-使用自己的代理)。

## 使用一个或多个代理

- **多个代理**：每行粘贴一个。应用会选速度最快的，失效时再换下一个。如果您自己的服务器或代理都没有响应，应用会先询问您，再使用免费服务器。
- **始终使用同一个地址**：打开 **所有方式与设置 → 适合有经验的用户 → 我的服务器**，然后点按某个代理旁的 **使用**。应用之后会一直使用它。
- **每次连接都换一个地址**：这种方式给程序使用，不适用于浏览器。请看[给程序使用的单一地址](one-address.zh-CN.md)。
- **在您的网站上检查长列表**：请看[检查自己的列表](check-my-list.zh-CN.md)。

**请留意**：代理卖家能看到您访问了哪些网站。普通代理不会加密，因此您的网络服务商和 Wi-Fi 所有者也能看到这些网站。

## 如果没有成功

- **“登录名或密码错误”。** 重新复制一遍。有些卖家只允许您使用在其网站账号中填写过的互联网地址连接。
- **代理没有响应。** 登录卖家账号，确认服务已付款并开启。
- **应用询问代理类型。** 在卖家发来的信息中找 HTTP、HTTPS 或 SOCKS5，然后选择对应类型。
- **SOCKS4。** VPN 不能使用这种较旧的类型。请向卖家索要 SOCKS5。
- **网站拒绝这个地址。** 许多人可能共用同一个代理。请向卖家换一个地址。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
