---
layout: guide
lang: zh-CN
title: "Fire TV Stick：安装我们的 VPN 应用"
description: "在 Fire OS 7 或更新版本的 Fire TV 上安装 Workbench VPN，使用遥控器操作并卸载。"
entrance: open
order: 20.6
---

# Fire TV Stick：安装我们的 VPN 应用

[English](fire-tv.md)

**需要的按钮：连接**

## 适合我的 Fire TV 吗

打开 **设置 → 我的 Fire TV（或 设备和软件）→ 关于**，查看系统版本。

- **Fire OS 7 或更新：** 可以安装此应用。根据 [Amazon 的列表](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html)，包括 Fire TV Stick 4K（2023）、4K Max（2023）和 4K Plus（2025）。第 3 代 Stick、Stick Lite 和初代 4K Max 也同样适用。
- **Fire OS 6 或更旧：** 无法安装，因为我们的应用需要 Android 8，而 [Fire OS 6 基于 Android 7.1](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html)。
- **Vega OS：** 我们的 Android 安装包无法在该系统上安装。这类设备包括例如 4K Select 和 2026 年新款电视棒，请查看[列表](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html)。

如果不适用，请使用电脑的 HDMI 线或带[自己服务器的路由器](tv-console-router.zh-CN.md#适合有经验的用户路由器)。

## 安装我们的 Android 应用

1. 打开 **设置 → 我的 Fire TV → 关于**，选中设备名称并按 7 次中间的确定键，即可显示 **开发者选项**。
2. 在 Amazon Appstore 中安装一款可通过网址下载文件的应用，例如 Downloader。
3. 在 **开发者选项** 中为该应用开启[允许来自未知来源的应用](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html)（或 **安装未知应用**）。
4. 在该应用中打开[下载页面](https://proxyworkbench.com/download.zh-CN.html)，下载 `android-armv7.apk`（[选择哪个文件](../phone/personal-vpn-android.md#which-file-to-take)）。如果 Fire TV 拒绝安装，再下载 `android-arm64.apk`。
5. 安装并打开 **Workbench VPN**，然后再关闭第 3 步开启的权限。
6. 按 **连接**，选择 **了解并连接**（包含陌生人的服务器）或 **不使用他人的服务器**，并同意 VPN 请求。

请勿通过陌生人的服务器输入密码或打开银行网站。

## 在我们的 Android 应用中使用遥控器

- 方向键移动亮色边框，中间键确认，返回键回到上一页。
- 在最后一行下方按向下键可移到 **首页**、**国家** 和 **更多**。
- 电视没有摄像头，因此无法在电视上扫描自己服务器的二维码。
- 如果应用提示 Android 没有显示权限窗口，说明 VPN 无法启动。请关闭其他设为始终开启的 VPN；如果仍不行，请改用线缆或路由器。

## 卸载应用

按 **断开连接**，然后在 Fire TV 上打开 **设置 → 应用程序 → 管理已安装的应用程序 → Workbench VPN →** [卸载](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
