---
layout: guide
lang: zh-CN
title: "免注册免费 Windows VPN（Windows 10/11）"
description: "在 Windows 10 或 11 上安装 Proxy Workbench，无需账号或广告，核对文件校验值后一键连接。"
entrance: open
order: 61
---

# 免注册免费 Windows VPN（Windows 10/11）

[English](free-vpn-windows.md)

Proxy Workbench 是一款适用于 Windows 10 和 11（64 位）的免费开源 VPN，无需账号、无广告、无需证件。点击 **连接** 后，应用会查找可用的服务器或代理，并让浏览器设置便于随时恢复。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.zh-CN.html">下载 Proxy Workbench</a></p>

## 如何在 Windows 上连接

1. 从[下载页面](https://proxyworkbench.com/download.zh-CN.html)下载 Windows 安装程序（或便携压缩包），打开前先核对 SHA-256 校验值。也可以在 PowerShell 中运行：`irm https://proxyworkbench.com/install.ps1 | iex`（[一键命令详情](connect.zh-CN.md#one-command)）。
2. 运行文件。如果 Windows 显示“Windows 已保护你的电脑”，点击 **更多信息**，再点击 **仍要运行**（[为什么会提示](../program/download-warnings.md#if-your-system-warns-about-a-download)）。
3. 打开 Proxy Workbench，在左侧选择 **互联网**，点击 **连接**。
4. 阅读首次关于免费服务器的提示：这些服务器由陌生人运行，他们能看到您打开的网站。点击 **明白，连接**，或点击 **仅不使用他人的服务器** 来跳过它们。
5. 等待显示 **您已连接** 或 **已开启，不经过服务器**。对于浏览器以外的应用，请开启[**整台电脑**](whole-computer.zh-CN.md)。使用完毕后点击 **断开连接**。

免费服务器属于陌生人：适合浏览公开网页和看视频，不适合输入密码、登录银行或处理工作文档（[它安全吗？](is-it-safe.zh-CN.md)）。源代码基于 AGPL-3.0-only 协议开源。

## 为什么 Windows SmartScreen 会提示警告？

Windows 版本目前还没有付费的发布者签名，因此即使是正版文件，SmartScreen 也会显示“未知发布者”。请先在下载页面核对 SHA-256 校验值，切勿关闭智能应用控制或杀毒软件警告。

## 支持 Windows 7 或智能应用控制吗？

Proxy Workbench 无法在 Windows 7 上运行；旧电脑可以改用同一家庭网络中较新电脑共享出来的连接（[Windows 7 指南](windows-7.zh-CN.md)）。智能应用控制会阻止未签名应用，请保持它开启，改用另一台电脑或 [Android 手机](phone-android.zh-CN.md)。

## 能只让一个 Windows 程序走 VPN 吗？

可以。在 **所有方式与设置 → 选择哪些网站走连接 → 程序** 下，选择 **仅这些程序走 VPN**，添加该程序，然后开启 **整台电脑的所有程序（VPN）**（[详情](one-program.zh-CN.md)）。

## 如果还是不行

- **杀毒软件删除了 `mihomo-`。** 这是随应用打包的开源网络辅助组件。请按[具体步骤](../program/download-warnings.md#the-antivirus-removes-only-the-network-component)处理，不要关闭杀毒软件。
- **只有浏览器走 VPN。** 请开启[**整台电脑**](whole-computer.zh-CN.md)，并确认 Windows 权限对话框。
- **程序崩溃后无法上网。** 重新打开 Proxy Workbench 以恢复代理设置，或查看[使用 VPN 后修复网络](fix-internet.zh-CN.md)。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
