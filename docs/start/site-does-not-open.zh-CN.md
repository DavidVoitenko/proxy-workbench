---
layout: guide
lang: zh-CN
title: "网站或聊天应用打不开"
description: "输入网址，查明是什么在阻拦，并查看可能有用的按钮。"
entrance: both
order: 2
---

# 网站或聊天应用打不开

[English](site-does-not-open.md)

输入网址。应用会查明是什么在阻拦，并提供一个可能有用的按钮。

**要找的按钮：查找网站打不开的原因**

## 操作步骤

1. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有安装应用？请先[下载](https://proxyworkbench.com/download.zh-CN.html)，再[按说明安全地打开它](../program/download-warnings.md#if-your-system-warns-about-a-download)。如果使用 Android 手机，请打开 [Workbench VPN](phone-android.zh-CN.md)，点按 **更多**，再点按 **网站打不开？**，输入网址并点按 **检查**，应用会告诉您该怎么做。
2. 点击 **所有方式与设置**，然后点击 **查找网站打不开的原因**。
3. 输入网站地址，例如 `example.org`。如果是聊天应用，请输入它的网址：`whatsapp.com`、`signal.org` 或 `discord.com`。Telegram 有[自己的按钮](telegram.zh-CN.md)。
4. 点击 **查找原因**。稍等片刻，应用会用简单的话说明原因，例如 **您的网络屏蔽了此网站**。
5. 点击下方的绿色大按钮，例如 **通过服务器打开**。
6. 刷新网站页面。

<img src="../assets/screenshots/open/why-result.webp" alt="网站打不开的原因和可能有用的绿色按钮" width="440">

## 您可能看到的按钮

- **通过服务器打开。** 网站在这里被屏蔽了。应用会连接并打开网站。
- **不用服务器打开网站**（位于 **其他方法** 下）。应用会寻找免费的绕过方法，不使用中间服务器。网站会看到您的真实地址。
- **更换 IP 地址**；如果您没有自己的服务器，也可以选择 **无需自有服务器的方式**。网络没有问题，是网站拒绝了您的连接；换一个地址可能有用。

**请留意**：应用从您的电脑访问网站来进行检查，因此当前网络会像看到普通访问一样看到这个请求。

## 如果没有成功

- **“这个网站在这里可以打开。”** 您的网络没有屏蔽它。请刷新页面或关闭浏览器扩展程序。
- **网站能打开，但聊天应用打不开。** 聊天应用还会访问其他地址。请点击[**连接**](connect.zh-CN.md)。
- **“这是推测。”** 有些检查没有收到回应。等一分钟，再点一次 **查找原因**。
- **只有少数网站能打开，例如银行。** 请看[只能打开获准的网站](allowed-sites-only.zh-CN.md)。
- **AI 服务拒绝连接。** 请看[ChatGPT 和其他 AI 服务](ai-services.zh-CN.md)。
- **其他情况。** 请看[不管用时怎么办](it-does-not-work.zh-CN.md)。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
