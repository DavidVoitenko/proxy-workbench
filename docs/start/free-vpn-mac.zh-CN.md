---
layout: guide
lang: zh-CN
title: "免注册免费 Mac VPN（支持 Apple Silicon 与 Intel）"
description: "在 macOS（Apple Silicon 与 Intel）上使用 Proxy Workbench，无需账号或广告，支持 Safari 和整台 Mac 模式。"
entrance: open
order: 62
---

# 免注册免费 Mac VPN（支持 Apple Silicon 与 Intel）

[English](free-vpn-mac.md)

Proxy Workbench 是一款适用于 macOS（Apple Silicon 和 Intel）的免费开源 VPN，无需账号、无广告、免注册。默认情况下，它会设置 macOS 系统代理，让 Safari 和其他浏览器立即可用，并在断开连接时恢复您的设置。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.zh-CN.html">下载 Proxy Workbench</a></p>

## 如何在 Mac 上连接

1. 从[下载页面](https://proxyworkbench.com/download.zh-CN.html)下载适用于您 Mac 的 `.dmg` 文件（或在终端安装：`curl -fsSL https://proxyworkbench.com/install.sh | sh`），并先核对 SHA-256 校验值。
2. 打开磁盘映像，将 Proxy Workbench 拖到 **应用程序** 文件夹。
3. 启动应用。如果 macOS 提示无法验证应用，点击 **完成**，打开 **系统设置 → 隐私与安全性 → 安全性**，然后点击 **仍要打开**（[详情](../program/download-warnings.md#if-your-system-warns-about-a-download)）。
4. 在左侧选择 **互联网**，点击 **连接**。如果系统要求修改代理设置，请输入 macOS 管理员密码确认。
5. 等待显示 **您已连接** 或 **已开启，不经过服务器**。可在应用内或时钟旁的菜单栏图标中断开连接。

免费服务器由陌生人运行，请勿通过它们打开网银、输入密码或处理工作文档（[它安全吗？](is-it-safe.zh-CN.md)）。对于忽略系统代理的程序，请开启[**整台电脑**](whole-computer.zh-CN.md)。

## 为什么 macOS 提示无法验证此应用？

Mac 版本目前还没有付费的 Apple Developer 签名，因此即使是正版文件，Gatekeeper 也会弹出警告。这个提示不代表发现了恶意软件。在点击 **仍要打开** 之前，请先在下载页面核对 SHA-256 校验值。

## 支持 Safari 吗？

支持。在默认的 **浏览器和大多数程序** 模式下，Proxy Workbench 会更新 macOS 的 HTTP 和 HTTPS 代理设置，Safari 无需任何浏览器扩展即可使用连接（[Mac Safari 指南](safari-mac.zh-CN.md)）。

## 能在 Mac 上只选单个应用走 VPN 吗？

不能。macOS 不会可靠地告诉应用是哪个程序发起了连接，因此 Mac 上隐藏了按应用选择的列表。请改在 **选择哪些网站走连接** 下使用 **除以下网站外的全部** 或 **仅我列出的网站**（[详情](whole-computer.zh-CN.md#只让部分网站通过连接)）。

## 如果还是不行

- **Safari 仍显示原来的国家。** 请在 macOS 设置中暂停 iCloud 专用代理，或开启[**整台电脑**](whole-computer.zh-CN.md)（[Safari 指南](safari-mac.zh-CN.md)）。
- **看不到“仍要打开”按钮。** 请先尝试启动一次应用，让 macOS 记录这次操作；该按钮会在约一小时内显示。
- **没有“完成”按钮。** 您的系统是 macOS 14 或更早版本。点击 **取消**，在 **应用程序** 中按住 Control 键点击应用，选择 **打开**，然后再次点击 **打开**。
- **另一个 VPN 正在运行。** 请先断开其他 VPN，或查看[已连接，但什么都打不开](connected-but-nothing-opens.zh-CN.md)。
- **程序崩溃后无法上网。** 重新打开 Proxy Workbench 以恢复代理设置，或按[使用 VPN 后修复网络](fix-internet.zh-CN.md)操作。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
