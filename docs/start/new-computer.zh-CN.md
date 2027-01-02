---
layout: guide
lang: zh-CN
title: "换一台电脑继续使用"
description: "用一个带密码的文件，就能带上服务器、代理和设置。"
entrance: both
order: 4
---

# 换一台电脑继续使用

[English](new-computer.md)

用一个带密码的文件，可以带上您的服务器、代理、设置和网站列表。新电脑会设置得和旧电脑一样。

**需要的按钮：转移到另一台电脑**

## 操作步骤

1. 在旧电脑上打开 Proxy Workbench，在左侧选择 **互联网**。点击 **所有方式与设置**，再点击 **转移到另一台电脑**。
2. 点击 **生成文件**，并记下密码。浏览器会将文件保存到“下载”文件夹。
3. 把文件带到新电脑上，例如放进 U 盘。
4. 在新电脑上打开同一页面，点击 **打开旧电脑上的文件**。选择文件并输入密码。还没有应用？请先[下载](https://proxyworkbench.com/download.zh-CN.html)，再[按说明安全地打开它](../program/download-warnings.md#if-your-system-warns-about-a-download)。
5. 点击 **是，全部转移**，再点击 **连接**。然后从 U 盘中删除该文件。

**哪些内容不会转移。** 检查结果、主机服务商的访问密钥、给亲友的邀请、Tor 和 SSH 密钥文件。页面会列出其中您已有的内容。

**请留意。** 拿到这个文件就能访问您的服务器。切勿把文件和密码一起发送。

## 如果没有成功

- **没有这个按钮。** 旧电脑上的应用版本较旧。[更新应用](../program/auto-update.md)，然后再查看。
- **忘了密码。** 在旧电脑上重新生成文件，系统会给它设置新密码。
- **旧电脑无法启动。** 还能访问它的磁盘吗？那就复制[数据文件夹](../program/storage.md#move-to-another-computer)。
- **也想带上检查结果。** 复制整个文件夹：[操作方法](../program/storage.md#move-to-another-computer)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
