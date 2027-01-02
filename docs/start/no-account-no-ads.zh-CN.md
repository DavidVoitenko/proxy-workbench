---
layout: guide
lang: zh-CN
title: "无需注册、无广告、无需证件的 VPN"
description: "Proxy Workbench 无需账号、无广告，不索要护照、邮箱或手机号。按步骤连接，并了解应该检查什么。"
entrance: open
order: 4.2
---

# 无需注册、无广告、无需证件的 VPN

[English](no-account-no-ads.md)

Proxy Workbench 和 **Workbench VPN** 无需注册、无广告，也不要求提供证件、邮箱、手机号、银行卡或进行年龄验证。下载应用，打开它，点击 **连接** 即可。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.zh-CN.html">下载 Proxy Workbench</a></p>

## 如何免注册连接

1. 从[下载页面](https://proxyworkbench.com/download.zh-CN.html)下载电脑版 Proxy Workbench 或 Android 版 **Workbench VPN**。在 Windows 和 Mac 上，请先核对 SHA-256 校验值（[下载警告](../program/download-warnings.md#if-your-system-warns-about-a-download)）。
2. 直接打开应用：没有注册界面、邮箱表单或付款步骤。
3. 点击 **连接**。阅读首次使用时的免费服务器提示，然后点击 **明白，连接**（Android 上为 **了解并连接**；在电脑上也可点击 **仅不使用他人的服务器** 来跳过免费服务器）。
4. 等待显示 **您已连接**（Android 上为 **已连接**）。使用完毕后点击 **断开连接**。

iPhone 或 iPad 用户请参阅[不用电脑在 iPhone 上使用免费 VPN](iphone-without-computer.zh-CN.md)。如果只想在浏览器中使用且不安装桌面软件，请参阅[浏览器扩展](extension.zh-CN.md)。

## 我们是如何做到的

- **无需账号。** 没有用户资料、登录流程，也没有我们自己的服务器。
- **无广告、无追踪。** 没有横幅广告、广告联盟、使用统计或自动崩溃报告。应用连接的每一个地址都列在[隐私说明](../privacy.md)中。
- **无需证件。** 绝不会索要护照、身份证、手机号、邮箱或付款方式。
- **开源代码与校验文件。** 源代码完全公开（电脑端为 [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE)，Android 端为 [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE)），并附带 SHA-256 发布校验值。

## 检查任何免费 VPN 时要看什么

- **为什么是免费的？** 运行服务器需要花钱。请查看应用是靠广告、出售浏览数据还是付费套餐盈利。Proxy Workbench 读取的是公开的第三方服务器列表，而不是自己运营付费服务器。
- **应用权限。** 在 Android 上，**Workbench VPN** 只申请 VPN 权限、仅在扫码时申请相机权限，以及自身更新所需的权限（[权限指南](android-permissions.zh-CN.md)）。
- **干净退出与自主掌控。** 优先选择能彻底[关闭或移除 VPN](turn-off-vpn.zh-CN.md)，并在需要更高信任度时随时切换到[自己的服务器](own-server.zh-CN.md)的开源工具。

## 为什么无广告、免注册还能免费？

Proxy Workbench 是一款开源程序，它通过公开的第三方服务器与代理列表，或通过您自己的密钥为您建立连接。它没有订阅费、没有广告联盟，也不需要维护用户账号。

## 无需注册意味着我隐身了吗？

不是。运行免费服务器的人仍能看到您的 IP 地址和您打开的网站名称。切勿通过陌生人的服务器输入密码、打开网银或发送证件或重要文件（[它安全吗？](is-it-safe.zh-CN.md)）。

## 手机上也能免账号使用吗？

可以。在 Android 8 及以上设备上，从下载页面安装 **Workbench VPN**，无需创建个人资料即可一键连接（[Android 指南](phone-android.zh-CN.md)）。

## 如果还是不行

- **系统提示未签名的下载文件有风险。** 打开前请在下载页面核对 SHA-256（[详情](../program/download-warnings.md#if-your-system-warns-about-a-download)）。
- **没有免费服务器响应。** 点击 **重试**，换一个国家，或阅读[无法使用](it-does-not-work.zh-CN.md)。
- **需要登录银行或重要账号。** 免费服务器属于陌生人，请改用[自己的服务器](own-server.zh-CN.md)。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
