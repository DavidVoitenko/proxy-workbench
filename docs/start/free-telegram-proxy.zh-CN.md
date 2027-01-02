---
layout: guide
lang: zh-CN
title: "可用的免费 Telegram 代理"
description: "在 Telegram 中打开经过检测的 SOCKS5 或 MTProto 代理，在电脑上使用本地桥接，或连接 VPN。"
entrance: open
order: 7.5
---

# 可用的免费 Telegram 代理

[English](free-telegram-proxy.md)

## 在 Telegram 中打开代理

1. 打开[免费 Telegram 代理](https://proxyworkbench.com/telegram-proxy.zh-CN.html)，查看列表的检测时间。
2. 轻点“**在 Telegram 中打开**”，在应用中轻点“**连接代理**”确认。如果应用没有打开，请试试“**通过 t.me 打开**”。
3. 如果想保存备用代理，请改用“**逐个添加**”。当前最快的 3 个代理会依次打开，每次轻点只打开一个。在 Telegram 中确认后，回到本页添加下一个。一次只有一个代理生效。

代理运营者能看到您的 IP 地址和连接时间。Telegram 会加密消息，因此运营者无法阅读消息内容。请勿向任何人透露登录验证码。

如果 MTProto 代理有推广频道，该频道会出现在聊天列表里。检测程序无法在登录前判断是否有推广频道。您可以更换代理或关闭代理。

## 收不到消息了怎么办？

在 Telegram 的代理设置中选择已保存的备用代理。也可以回到页面，轻点“**下一个**”，打开新地址并再次确认。如果所有代理都没有响应，请刷新页面，看看列表有没有更新，或试试下方的本地桥接。

## 关闭或移除代理

在手机上，打开“**设置 → 数据和存储 → 代理设置**”。在 Telegram Desktop 中，打开“**设置 → 高级 → 连接类型**”。

关闭“**使用代理**”，或选择“**禁用代理**”。要移除已保存的地址，请打开它的菜单并选择“**删除**”。其他应用的设置不变。

## 如何检测列表中的代理

GitHub 上的检测程序通过每个 SOCKS5 或 MTProto 代理发送两次 Telegram 初始请求，间隔至少 10 秒。页面显示最多 20 个地址，每个地址显示两次中较慢的响应时间。您所在网络的结果可能不同。检测在登录前结束，不测试通话，也不验证服务器身份。

公开列表来自 [monosans/proxy-list](https://github.com/monosans/proxy-list) ([MIT](https://github.com/monosans/proxy-list/blob/main/LICENSE)) 和 [0xRadikal/Free-Telegram-Proxy](https://github.com/0xRadikal/Free-Telegram-Proxy) ([MIT](https://github.com/0xRadikal/Free-Telegram-Proxy/blob/main/LICENSE))。

## 在电脑上使用本地桥接（无需第三方服务器）

如果只想在电脑上收发消息，又不想让流量经过陌生人的服务器，建议使用这种方法。

1. 打开 Proxy Workbench，选择“**互联网**”。
2. 打开“**所有方式与设置 → 免费方式：无需服务器、Telegram → Telegram**”。
3. 点击“**为 Telegram 开启**”，再点击“**在 Telegram 中打开**”。
4. 在 Telegram 中点击“**连接代理**”（`127.0.0.1`）。聊天期间请保持 Proxy Workbench 运行。

完整步骤和关闭方法请参阅[恢复使用 Telegram](telegram.zh-CN.md)。

## 查找 SOCKS5 代理的其他方法

以下列表只检测网页访问情况。代理能否用于 Telegram，还需要在应用中试一下。

- **通过实时列表：** 打开 [servers.zh-CN.html](https://proxyworkbench.com/servers.zh-CN.html#links-proxies)，复制 `proxies/socks5.txt`。GitHub 每 3 小时检测并更新一次。如果打不开 GitHub，请使用“**镜像**”链接。将其中一个地址粘贴到 Telegram 的代理设置中。
- **通过电脑应用：** 选择“**检测 → 更多设置**”，在“**代理用途**”下选择“**Telegram 网页版**”，点击“**查找**”。点击“**复制**”可获取可用地址列表。也可以开启“**网关**”（`127.0.0.1:8899`），再点击“**在 Telegram Desktop 中打开**”。请参阅[查找免费代理](find-free-proxies.zh-CN.md)和[让程序只用一个地址](one-address.zh-CN.md)。
- **通过 Android 手机：** 在 **Workbench VPN** 中打开“**更多 → 免费代理 → 查找代理**”，按 **SOCKS5** 筛选，复制一个地址并粘贴到 Telegram 的代理设置中。

## 使用免费 Telegram 代理前要知道的事

- **语音和视频通话：** “**Telegram 网页版**”只检测公开网页，不测试通话。大多数免费 SOCKS5 代理和本地网关无法转发 UDP 流量。要通话，请一键连接并开启[**整台电脑**](whole-computer.zh-CN.md)，或在 Android 的 **Workbench VPN** 中使用支持 UDP 的服务器。
- **有效期短：** 免费代理很快就会失效。请在使用前重新检测。
- **安全性：** 免费代理由陌生人运营。Proxy Workbench 绝不会索要您的 Telegram 登录验证码或密码（[Telegram 常见问题](https://telegram.org/faq)）。消息仍由 Telegram 照常加密。
- **自己的代理：** 如果您有自己的 SOCKS5 或 MTProto 列表，请参阅[迁移个人 SOCKS5 和 MTProto 设置](../gateway/telegram-profile.md)。

遇到问题？请询问 AI，或通过 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 联系项目团队。
