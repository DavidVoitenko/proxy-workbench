---
layout: guide
lang: zh-CN
title: "连接 iPhone"
description: "扫一个二维码，就能把密钥从电脑转到 iPhone 上。"
entrance: open
order: 6
---

# 连接 iPhone

[English](phone-iphone.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **需要比 3.3.3 更新的版本。** 版本号写在应用页面的最下方。如果[版本列表](https://github.com/DavidVoitenko/proxy-workbench/releases)里没有更新的版本，应用里就还没有这些按钮。
<!-- {% endcomment %} -->

**没有[密钥](i-have-a-key.zh-CN.md)，iPhone 就连不上。** Proxy Workbench 没有自己的 iPhone 应用。您的电脑会显示一个二维码，再由 App Store 里的一个应用来扫描。之后，手机不需要电脑也能用。

**要找的按钮：显示二维码**

## 操作步骤

1. 在 iPhone 上，从[下面的列表](#安装哪个应用)里选一个应用装好。请核对开发者的名字，因为有些应用长得很像。
2. 在电脑上打开 Proxy Workbench。选择 **开放互联网**，再选择 **手机和其他人** 和 **连接手机**。
3. 在 **手机上的应用** 中，从 iPhone 列表里选择同一个应用。在 **密钥** 中选择您的密钥。
4. 点击 **显示二维码**。这时会出现一个黑白相间的方形图案。
5. 在手机上打开那个应用，点按加号，选择扫描二维码。把摄像头对准这个图案。
6. 在那个应用里打开连接。iPhone 会问是否允许它添加 VPN 配置。请允许。
7. 打开之前打不开的网站。

<!-- screenshot: ../assets/screenshots/open/phone-qr.png | alt: 电脑显示一个二维码，里面是给手机用的密钥 -->

## 安装哪个应用

- **Hiddify Proxy & VPN**，开发者 Holistic Resilience。免费，扫描二维码。
- **Happ - Proxy Utility**，开发者 Flyfrog LLC。免费，扫描二维码。
- **Streisand**，开发者 ARCADIA ODYSSEY INC。免费，扫描二维码。
- **Shadowrocket**，开发者 Shadow Launch Technology Limited。2.99 美元，扫描二维码。俄罗斯区 App Store 里也有。
- **Karing**，开发者 Supernova Nebula LLC。免费，需要粘贴密钥。俄罗斯区 App Store 里也有。

以上是 2026 年 12 月 22 日在美国区和俄罗斯区 App Store 里看到的情况。价格是美国区的价格。

> 这个二维码就是您的密钥。不要给陌生人看，也不要把它的图片发到网上。这些应用是别人做的，不归本项目管。

## 如果没有成功

- **没有二维码。** 选择 Karing 时，电脑不显示二维码。请把密钥发给自己，例如用电子邮件，然后在 iPhone 上复制它。在 Karing 里打开设置，添加配置，粘贴密钥，返回后再连接。
- **您没有电脑。** 请在 iPhone 上复制密钥，用同样的方法粘贴到上面的某个应用里。
- **App Store 里没有这个应用。** 请从列表里换一个。
- **免费应用一打开就要钱。** 您很可能装错了。请核对开发者。
- **“此应用不支持的密钥”。** 请换一个应用，或者换一个密钥。
- **手机连上了，网站却打不开。** 请换一个密钥试试。如果只有银行和政务网站能打开，请看[只能打开少数获准的网站](allowed-sites-only.zh-CN.md)。

没有成功？请询问 AI，或写信给[项目支持](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
