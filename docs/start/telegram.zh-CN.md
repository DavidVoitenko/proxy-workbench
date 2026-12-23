---
layout: guide
lang: zh-CN
title: "在电脑上恢复使用 Telegram"
description: "不用密钥，也不用服务器，只要应用开着，就能收发 Telegram 消息。"
entrance: open
order: 4
---

# 在电脑上恢复使用 Telegram

[English](telegram.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **需要比 3.3.3 更新的版本。** 版本号写在应用页面的最下方。如果[版本列表](https://github.com/DavidVoitenko/proxy-workbench/releases)里没有更新的版本，应用里就还没有这些按钮。
<!-- {% endcomment %} -->

您不需要密钥，也不需要服务器。应用让 Telegram 的数据走 Telegram 官网所用的地址，所以中间没有陌生人的服务器。消息和平时一样，由 Telegram 自己加密。这个方法用来收发消息。要打电话，您需要[密钥](i-have-a-key.zh-CN.md)。

**要找的按钮：为 Telegram 开启**

## 操作步骤

1. 打开 Proxy Workbench，在左侧选择 **开放互联网**。第一次使用时，点击 **打开被屏蔽的网站**。还没有安装应用？请先[下载](https://davidvoitenko.github.io/proxy-workbench/download.zh-CN.html)，再[按说明安全地打开它](../download-warnings.md#if-your-system-warns-about-a-download)（英文页面）。
2. 点击 **没有自己的密钥时**，再点击 **Telegram**。
3. 点击 **为 Telegram 开启**。按钮会变成 **在 Telegram 中打开**。
4. 点击 **在 Telegram 中打开**。如果浏览器问您要不要打开 Telegram，请同意。
5. Telegram 会弹出一个关于代理服务器的小窗口，地址是 `127.0.0.1`。这就是您自己的电脑。请点击 **连接代理（Connect Proxy）**。几秒钟后，聊天内容就会开始更新。

<!-- screenshot: ../assets/screenshots/open/telegram-on.png | alt: Telegram 已开启，可以看到“在 Telegram 中打开”按钮 -->

Proxy Workbench 绝不会向您要 Telegram 账号的验证码或密码。

使用 Telegram 时，请让应用一直开着。浏览器里的应用页面可以关掉：应用会继续运行，直到您在时钟旁边的应用菜单里选择 **退出（Quit）**。这个方法只对这台电脑上的 Telegram 有效。手机请看 [Android 手机](phone-android.zh-CN.md)或 [iPhone](phone-iphone.zh-CN.md)。

## 以后不需要了怎么办

在 Telegram 中打开 **设置（Settings）→ 高级（Advanced）→ 连接类型（Connection type）**，选择 **禁用代理（Disable proxy）**。如果您删除了 Proxy Workbench，却忘了这一步，Telegram 会一直找它，结果总是连不上。

## 如果没有成功

- **Telegram 一直显示正在连接。** 请在应用中点击 **关闭**，然后重新点击 **为 Telegram 开启** 和 **在 Telegram 中打开**。
- **关掉应用后，Telegram 就不能用了。** 请重新启动应用，或者按上面的说明禁用代理。
- **怎么都不行。** 您的网络可能连 Telegram 的官网也屏蔽了。这时您需要[密钥](i-have-a-key.zh-CN.md)，或者[不用密钥的其他方法](no-key.zh-CN.md)。

没有成功？请询问 AI，或写信给[项目支持](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
