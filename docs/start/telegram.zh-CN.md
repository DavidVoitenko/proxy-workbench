---
layout: guide
lang: zh-CN
title: "恢复 Telegram"
description: "应用运行时，无需服务器或账户即可恢复 Telegram 消息。"
entrance: open
order: 7
---

# 恢复 Telegram

[English](telegram.md)

在电脑上不需要服务器。应用会在 `127.0.0.1` 启动本地网页代理（MTProto/SOCKS5），并通过 TLS WebSocket 将 Telegram 连接至官方网页入口（`web.telegram.org`，[Telegram MTProto 传输协议](https://core.telegram.org/mtproto/mtproto-transports)），不经过别人的服务器。开启无服务器绕过时，网页入口会经由它路由；如果已连接 VPN 时网页地址无法访问，则会改走当前运行的 VPN。您的网络服务商能看到这个地址。消息仍由 Telegram 像往常一样加密。此方法适用于收发消息。要打电话，请[一键连接](connect.zh-CN.md)，并开启[**整台电脑**](whole-computer.zh-CN.md)。需要经过检查的 SOCKS5 代理？请参阅[可用的 Telegram 免费代理](free-telegram-proxy.zh-CN.md)。

**需要的按钮：为 Telegram 开启**

## 在电脑上

1. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有应用？[下载应用](https://proxyworkbench.com/download.zh-CN.html)，并[安全地打开](../program/download-warnings.md#if-your-system-warns-about-a-download)。
2. 点击 **所有方式与设置**，然后点击 **免费方式：无需服务器、Telegram** 和 **Telegram**。
3. 点击 **为 Telegram 开启**。按钮变成 **在 Telegram 中打开** 后，再点击一次。
4. Telegram 会显示一个代理服务器小窗口，地址是 `127.0.0.1`。这是您自己的电脑。点击 **连接代理**。
5. 几秒后，聊天内容就会开始更新。


<img src="../assets/screenshots/open/telegram-on.zh-CN.webp" alt="Telegram 已开启，显示“在 Telegram 中打开”按钮" width="440">

**请留意。** Proxy Workbench 绝不会向您索要 Telegram 账户的验证码或密码。

使用 Telegram 时，请让应用保持运行。您可以关闭浏览器中的应用页面；只有退出应用后才会停止：Mac 上在时钟旁的菜单中退出；Windows 上从“开始”菜单选择 **退出 Proxy Workbench**。每次启动应用后，都要在这里重新开启。这只适用于这台电脑上的 Telegram。

## 在 Android 手机上

1. 打开 [Workbench VPN](phone-android.zh-CN.md)，点按 **连接**。
2. 等到显示 **已连接**，查看下方一行文字。如果那里显示了国家名称，说明 Telegram 会通过服务器连接，请打开 Telegram。
3. 如果显示 **不使用服务器**，其他网站可能可以打开，但 Telegram 仍可能无法连接。点按 **国家**，选择一个国家并重新连接；这时应用只会使用服务器。

iPhone 用户可以试试[这三种方法](phone-iphone.zh-CN.md)。

## 不再需要时

在 Telegram 中打开 **设置 → 高级 → 连接类型**，选择 **禁用代理**。如果删除 Proxy Workbench 时忘了这一步，Telegram 会一直尝试连接它，导致无法连接。

## 如果还是不行

- **Telegram 一直显示正在连接。** 在应用中点击 **关闭**，再依次点击 **为 Telegram 开启** 和 **在 Telegram 中打开**。
- **关闭应用或重启电脑后 Telegram 就不能用了。** 启动应用，打开原来的页面，再次点击 **为 Telegram 开启**。Telegram 会自动重新连接。也可以按上面的说明关闭代理。
- **还是不行。** 您的网络也可能屏蔽了 Telegram 网站。这种情况下，请[一键连接](connect.zh-CN.md)。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
