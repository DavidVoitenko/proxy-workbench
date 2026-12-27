---
layout: guide
lang: zh-CN
title: "在华为手机或平板上使用 VPN"
description: "查看华为设备运行的是 EMUI/HarmonyOS 2 至 4 还是 HarmonyOS NEXT (5+)，以安装 Workbench VPN 或改用代理。"
entrance: open
order: 2.3
---

# 在华为手机或平板上使用 VPN

[English](huawei.md)

您想在华为设备上使用 Workbench VPN，但不确定 `.apk` 文件能否安装，还是需要改用电脑代理。

## 检查 Android 兼容性

打开 设置 → 关于手机（另请参阅 [华为支持](https://consumer.huawei.com/en/support/) 和 [华为开发者](https://developer.huawei.com/consumer/en/)）：

| 系统版本 | 能否运行 Workbench VPN？ | 建议做法 |
| --- | --- | --- |
| EMUI 10 至 14 | 如果设备支持 Android 10 或更高版本 | 按下方步骤直接安装 Workbench VPN |
| 支持 Android 应用的 HarmonyOS 2 至 4 | 如果设备支持 Android 10 或更高版本 | 按下方步骤直接安装 Workbench VPN |
| EMUI 9 或更早版本（Android 9 或更早） | 不可以 | 使用[电脑](tv-console-router.zh-CN.md)或[另一部手机](share-from-phone.zh-CN.md)提供的 Wi-Fi 代理 |
| HarmonyOS NEXT / HarmonyOS 5+ | 不可以 | 不支持运行 Android `.apk` 文件；请改用[电脑](tv-console-router.zh-CN.md)、[另一部手机](share-from-phone.zh-CN.md)或[路由器](home-router.zh-CN.md)提供的代理 |

## 在 EMUI 10+ 或 HarmonyOS 2 至 4 (Android) 上安装

1. 打开[下载页面](https://proxyworkbench.com/download.zh-CN.html#android)，下载 `ARM64` 的 `.apk` 文件。
2. 打开 设置 → 安全（或 安全与隐私）→ 更多安全设置 → 安装外部来源应用，允许您的浏览器安装应用。
3. 打开已下载的 `.apk`。如果 HarmonyOS 纯净模式提示该应用非华为应用市场来源，仅在您是从我们官方页面下载并核对了 SHA-256 后才继续安装。
4. 打开 Workbench VPN，依次点按 **开始** 和 **连接**，然后同意 VPN 连接提示。
5. 关闭第 2 步中开启的外部来源安装权限。您也可以打开 设置 → 电池 → 应用启动管理，找到 Workbench VPN，关闭自动管理并保持允许后台活动，防止系统关闭 VPN。

免费服务器属于陌生人，对方能看到您访问了哪些网站。请勿通过免费服务器使用银行或输入密码（[是否安全？](is-it-safe.zh-CN.md)）。

## 如果没有成功

- 文件无法打开或提示不兼容。您的设备可能运行的是 HarmonyOS NEXT (5+) 或 EMUI 9 及更早版本。请改用[电脑](tv-console-router.zh-CN.md)或 [Android 手机](share-from-phone.zh-CN.md)提供的 Wi-Fi 代理，或[使用自己服务器的路由器](home-router.zh-CN.md)。
- 系统提示恶意软件或病毒。请立即停止，不要绕过警告；请在下载页面核对文件的 SHA-256。
- 息屏后 VPN 断开。请检查第 5 步中的应用启动管理电池设置。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
