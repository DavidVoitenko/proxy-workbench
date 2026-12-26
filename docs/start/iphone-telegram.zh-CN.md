---
layout: guide
lang: zh-CN
title: "通过 Telegram 小程序在 iPhone 上使用免费 VPN"
description: "了解我们的一键 iPhone 页面如何在 Safari 和 Telegram 内运行，为什么会先打开 Safari，以及 Telegram 被屏蔽时怎么办。"
entrance: open
order: 14.8
---

# 通过 Telegram 小程序在 iPhone 上使用免费 VPN

[English](iphone-telegram.md)

Telegram 自己无法在 iPhone 上开启 VPN：Apple 只允许已安装的应用这样做。Telegram 小程序甚至不能直接启动其他应用，因为 Telegram 只允许它打开普通的 `http` 和 `https` 链接。

我们的 [iPhone VPN 页面](https://proxyworkbench.com/iphone.zh-CN.html)既可以直接在 Safari 中打开，也可以作为 Telegram 小程序使用，不需要额外服务器或机器人后端。

## 如何连接

1. 打开 [iPhone VPN 页面](https://proxyworkbench.com/iphone.zh-CN.html)（发布后也可以在 Telegram 内从项目机器人打开）。
2. 选择 **Karing**、**Hiddify** 或 **Happ**；如果还没有安装，请先从 App Store 下载。
3. 选择一个国家（避开您自己所在的国家），或保留 **All countries**。
4. 点按 **Add to Karing**（或您选择的应用）。
   - 在 **Safari** 中，浏览器会直接询问是否打开应用。
   - 在 **Telegram** 中，会先打开一个带按钮的 Safari 页面。在那里点按 **Open**，再在弹窗中确认。
5. 在应用中确认添加订阅，然后点击连接。首次使用时，iPhone 会询问是否允许添加 VPN 配置：点按 **允许** 并输入解锁密码。

各应用的完整图文步骤和排错说明，请参阅[不用电脑在 iPhone 上使用免费 VPN](iphone-without-computer.zh-CN.md)、[五款免费应用对比表](iphone-apps.zh-CN.md)以及[iPhone 方式选择器](iphone.zh-CN.md)。

## 安全与隐私

- 免费服务器由陌生人运行，他们能看到您打开了哪些网站。不要通过它们输入密码或打开银行网站。
- **应用由其他人开发。** 请在 App Store 核对开发者名称（Karing 为 Supernova Nebula LLC，Hiddify 为 Holistic Resilience，Happ 为 Flyfrog LLC）。
- **不会读取 Telegram 中的任何数据。** 我们的页面不加载来自 `telegram.org` 的外部脚本。在 Telegram 内打开时，它会立即从页面地址中移除 Telegram 启动数据（姓名、账号 ID 和语言），从不读取，也不会向项目发送任何内容。和任何网站一样，加载页面和服务器列表时 GitHub 会看到您的 IP 地址。

## Telegram 打不开？

如果 Telegram 本身已被屏蔽，小程序也无法加载。请直接在 Safari 中打开 [iPhone VPN 页面](https://proxyworkbench.com/iphone.zh-CN.html)，或查看[可用的免费 Telegram 代理](free-telegram-proxy.zh-CN.md)，了解免费 SOCKS5 代理和电脑端本地桥接方案。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
