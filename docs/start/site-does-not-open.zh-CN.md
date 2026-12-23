---
layout: guide
lang: zh-CN
title: "网站或聊天应用打不开"
description: "输入网址，查出是什么在阻拦，再给您一个可能有用的按钮。"
entrance: open
order: 1
---

# 网站或聊天应用打不开

[English](site-does-not-open.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **需要比 3.3.3 更新的版本。** 版本号写在应用页面的最下方。如果[版本列表](https://github.com/DavidVoitenko/proxy-workbench/releases)里没有更新的版本，应用里就还没有这些按钮。
<!-- {% endcomment %} -->

输入网址，应用会查出是什么在阻拦，并给您一个可能有用的按钮。本页讲的是在电脑上怎么做。如果您用的是手机，请看 [Android 手机](phone-android.zh-CN.md)或 [iPhone](phone-iphone.zh-CN.md)。

**要找的按钮：查找原因**

## 操作步骤

1. 打开 Proxy Workbench。它会像网页一样出现在浏览器里。还没有安装应用？请先[下载](https://davidvoitenko.github.io/proxy-workbench/download.zh-CN.html)，再[按说明安全地打开它](../download-warnings.md#if-your-system-warns-about-a-download)（英文页面）。
2. 在左侧选择 **开放互联网**。第一次使用时，应用会问您想做什么，请点击 **打开被屏蔽的网站**。
3. 点击 **这个网站为什么打不开？**，就会出现填写网址的输入框。
4. 在 **网站地址** 中输入网站，例如 `example.org`。如果是聊天应用，就输入它的官网：`whatsapp.com`、`signal.org` 或 `discord.com`。Telegram 有[专门的按钮](telegram.zh-CN.md)。
5. 点击 **查找原因**。稍等一会儿，您会看到用大白话写的原因，下面还有一个绿色按钮。
6. 点击这个绿色按钮，再按旁边的提示操作。
7. 刷新那个网站的页面。

<!-- screenshot: ../assets/screenshots/open/why-result.png | alt: 网站打不开的原因，以及一个可能有用的绿色按钮 -->

## 您可能看到哪个按钮

- **不用服务器打开网站。** 应用会免费寻找绕过屏蔽的方法。等它提示方法已开启，再点击 **用于浏览器和大多数程序**。
- **添加密钥。** 这个网站只能通过其他国家的服务器打开。[我有密钥](i-have-a-key.zh-CN.md) · [我没有密钥](no-key.zh-CN.md)
- **通过连接打开。** 您已经有密钥了，应用会直接使用它。
- **更换 IP 地址。** 网络没有问题，是网站自己不让您进。

## 如果没有成功

- **“这个网站在这里可以打开”。** 您的网络没有屏蔽它。请刷新页面，或者关闭浏览器的扩展程序。
- **网站能打开，聊天应用却不行。** 聊天应用还要用到别的地址。请[用密钥连接](i-have-a-key.zh-CN.md)。
- **“这是推测”。** 有些检查没有得到回应。请等一分钟，再点一次 **查找原因**。
- **只有银行和政务网站能打开。** 请看[只能打开少数获准的网站](allowed-sites-only.zh-CN.md)。
- **左侧没有“开放互联网”。** 只有比 3.3.3 更新的版本才有它。您的版本号写在应用页面的最下方。新版本会出现在[版本列表](https://github.com/DavidVoitenko/proxy-workbench/releases)里。
- **其他情况。** 请看[不管用时怎么办](it-does-not-work.zh-CN.md)。

没有成功？请询问 AI，或写信给[项目支持](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
