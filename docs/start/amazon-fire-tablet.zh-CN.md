---
layout: guide
lang: zh-CN
title: "在 Amazon Fire 平板上使用 VPN"
description: "检查 Fire 平板运行的是 Fire OS 7 还是更旧的版本，然后安装 Workbench VPN 或使用 Wi-Fi 代理。"
entrance: open
order: 3.7
---

# 在 Amazon Fire 平板上使用 VPN

[English](amazon-fire-tablet.md)

Amazon Fire 平板没有预装 Google Play，且较旧的 Fire OS 版本太老，无法安装 Workbench VPN（Android 应用）。

## 检查 Fire OS 版本

打开 **Settings → Device Options → System Updates** 查看 Fire OS 版本（请参阅 [Amazon 平板型号列表](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)）：

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8)（基于 Android 11，API 30）满足 Android 版本要求。例如 Fire 7（第 12 代，2022 年）、Fire HD 8（第 12 代，2022 和 2024 年）、Fire HD 10（第 13 代，2023 年）和 Fire Max 11（第 13 代，2023 年）。
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7)（基于 Android 9）也可以。
- Fire OS 6（基于 Android 7.1）或更旧版本：Workbench VPN 需要 Android 8 或更高版本，无法安装。请改用来自[手机](share-from-phone.zh-CN.md)或[电脑](tv-console-router.zh-CN.md#old-phone)的 Wi-Fi 代理，或使用[路由器](home-router.zh-CN.md)。

## 在 Fire OS 7+ 上安装 Android 应用

1. 在平板上打开 Silk Browser，前往[下载页面](https://proxyworkbench.com/download.zh-CN.html#android)并下载 `ARM64` `.apk` 文件。如果无法安装，请改试 `ARMv7`。
2. 打开 **Settings → Security & Privacy → Apps from Unknown Sources**（或 Install unknown apps）。
3. 允许 Silk Browser（或用来打开 `.apk` 的文件管理器）安装应用。
4. 打开下载的 `.apk` 文件，点按 **安装**。
5. 返回第 2 步中的设置，重新关闭此权限。
6. 打开 Workbench VPN，点按 **开始**，再点按 **连接**，并确认 VPN 提示。

免费服务器归陌生人所有，他们能看到您访问了哪些网站。请不要通过它们使用银行或输入密码（[这安全吗？](is-it-safe.zh-CN.md)）。

## 如果还是不行

- **“There was a problem parsing the package.”**（解析程序包时出现问题。）通常是平板运行的是 Fire OS 6 或更旧版本（Android 7.1 或更低），或者文件未下载完整。请先删除文件并检查 Fire OS 版本。
- 架构不匹配错误。请从同一下载页面改用 `ARMv7` `.apk`。
- 提示未知开发者。从 Amazon Appstore 以外安装时这是正常提示。如果提示涉及恶意软件或病毒，请立即停止，不要关闭安全检查。
- 需要其他方法。从[电脑](tv-console-router.zh-CN.md#old-phone)或 [Android 手机](share-from-phone.zh-CN.md)通过 Wi-Fi 代理共享 VPN。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
