---
layout: guide
lang: zh-CN
title: "可用的免费 Telegram 代理"
description: "通过无需陌生人服务器的本地桥接、每 3 小时检测一次的新鲜免费 SOCKS5 代理，或一键 VPN 恢复使用 Telegram。"
entrance: open
order: 7.5
---

# 可用的免费 Telegram 代理

[English](free-telegram-proxy.md)

在 Proxy Workbench 中有三种方法：在电脑上使用不经过第三方服务器的本地桥接、使用[服务器页面](https://proxyworkbench.com/servers.zh-CN.html#links-proxies)或应用里经过检测的免费 SOCKS5 代理，或者直接开启完整的一键 VPN。

**需要的按钮：为 Telegram 开启**

## 1. 电脑上的本地桥接（不经过第三方服务器）

最适合在电脑上收发消息，且不把流量交给陌生人：

1. 打开 Proxy Workbench，选择 **互联网**。
2. 打开 **所有方式与设置 → 免费方式：无需服务器、Telegram → Telegram**。
3. 点击 **为 Telegram 开启**，再点击 **在 Telegram 中打开**。
4. 在 Telegram 中点击 **连接代理**（`127.0.0.1`）。聊天期间请让 Proxy Workbench 保持运行。

完整步骤以及之后如何关闭，请查看：[恢复 Telegram](telegram.zh-CN.md)。

## 2. 经过检测的免费 SOCKS5 代理

- **从实时页面获取：** 打开 [servers.zh-CN.html](https://proxyworkbench.com/servers.zh-CN.html#links-proxies)，复制 `proxies/socks5.txt`（GitHub 每 3 小时更新一次；如果 GitHub 打不开，请使用 **镜像** 链接）。将其中一个地址粘贴到 Telegram 的代理设置中。
- **在电脑应用中：** 选择 **检测 → 更多设置**，在 **代理用途** 下选择 **Telegram 网页版**，然后点击 **查找**。点击 **复制** 获取可用地址列表，或开启 **网关**（`127.0.0.1:8899`）并点击 **在 Telegram Desktop 中打开**。请参阅[查找可用的免费代理](find-free-proxies.zh-CN.md)和[一个地址供我的程序使用](one-address.zh-CN.md)。
- **在 Android 手机上：** 在 **Workbench VPN** 中打开 **更多 → 免费代理 → 查找代理**，按 **SOCKS5** 筛选，复制一个地址并粘贴到 Telegram 的代理设置中。

## 坦白说说免费 Telegram 代理

- **语音和视频通话：** 选择 **Telegram 网页版** 时只检测公开网页，不检测通话。大多数免费 SOCKS5 代理和本地网关不支持 UDP。要进行通话，请一键连接并开启[**整台电脑**](whole-computer.zh-CN.md)（或在 Android 上使用 **Workbench VPN** 并选择支持 UDP 的服务器）。
- **有效期短：** 免费代理很快就会失效，请在使用前重新检测。
- **安全性：** 免费代理由陌生人运行。Proxy Workbench 绝不会索要您的 Telegram 登录验证码或密码（[Telegram FAQ](https://telegram.org/faq)）。消息仍由 Telegram 像往常一样加密。
- **自己的代理：** 如果您有自己的 SOCKS5 或 MTProto 列表，请参阅[迁移个人 SOCKS5 和 MTProto 设置](../gateway/telegram-profile.md)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
