---
layout: guide
lang: zh-CN
title: "把您的网络分享给亲友"
description: "您那里的网站都能正常打开。让亲友通过您的电脑上网。"
entrance: open
order: 7
---

# 把您的网络分享给亲友

[English](help-relatives.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **需要比 3.3.3 更新的版本。** 版本号写在应用页面的最下方。如果[版本列表](https://github.com/DavidVoitenko/proxy-workbench/releases)里没有更新的版本，应用里就还没有这些按钮。
<!-- {% endcomment %} -->

您那里的网站都能正常打开，亲友那里却不行。只要您家里的电脑开着，亲友就可以通过它上网。这是免费的。不过，只有您的运营商允许别人连到您的电脑时，这个办法才行得通：开始分享时，应用会检查这一点。

> **您的访客在网上做的一切，看起来都像是您做的。** 您的运营商能看到访客打开了哪些网站。只分享给您信任的人，并先确认运营商允许这样做。

**要找的按钮：开始分享**

## 操作步骤

1. 在您的电脑上打开 Proxy Workbench，在左侧选择 **开放互联网**。第一次使用时，点击 **打开被屏蔽的网站**。还没有安装应用？请先[下载](https://davidvoitenko.github.io/proxy-workbench/download.zh-CN.html)，再[按说明安全地打开它](../download-warnings.md#if-your-system-warns-about-a-download)（英文页面）。
2. 点击 **手机和其他人**，再点击 **帮助亲友：分享您的网络**。您会看到一段警告和三个数字：每天 2000 MB、30 天、一个人。这些可以不改。
3. 点击 **查看将要更改的内容**。应用会告诉您，它要在这台电脑上打开哪些端口。
4. 勾选 **我信任这些人并了解风险**。
5. 点击 **开始分享**。如果 Windows 或 macOS 问您是否允许传入连接，请同意。
6. 点击 **复制邀请**。只把它发给这一个人，并且用对方那里肯定能用的方式，例如电子邮件。千万不要发到群聊里：谁拿到它，谁就能用您的网络。

<!-- screenshot: ../assets/screenshots/open/help-sharing.png | alt: 正在分享网络，可以看到“复制邀请”和“停止分享”按钮 -->

## 您的亲友要做什么

1. 在 **开放互联网** 中点击 **没有自己的密钥时**，再点击 **来自亲友的邀请**。
2. 粘贴完整的邀请，点击 **添加**，再点击 **连接**。

在手机上，邀请就是一个普通的密钥，请看 [Android 手机](phone-android.zh-CN.md)或 [iPhone](phone-iphone.zh-CN.md)。亲友没有这个应用，也下载不了？请[不用网络，直接传给对方](without-internet.zh-CN.md)。

不要让电脑进入睡眠。想结束时，请点击 **停止分享**。

## 如果没有成功

- **“您的运营商不允许从外部连接这台电脑”。** 很多运营商让好几户人家共用一个地址。请租一台[自己的服务器](own-server.zh-CN.md)，再把它的密钥发给亲友。
- **本来能用，后来不行了。** 很可能是您家的网络地址变了。请点击访客名字旁边的 **复制邀请**，重新发给对方。
- **速度很慢。** 每个网页都要经过您的网络两次，一进一出。
- **您和亲友那里的网站都被屏蔽。** 分享网络帮不上忙。如果您有能用的密钥，请[把它传给对方](without-internet.zh-CN.md)。

没有成功？请询问 AI，或写信给[项目支持](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
