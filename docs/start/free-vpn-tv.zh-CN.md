---
layout: guide
lang: zh-CN
title: "免费智能电视与电视盒子 VPN"
description: "直接在 Android TV、Google TV 和 Fire TV（Fire OS 8+）上安装 Workbench VPN，并说明 Samsung、LG 和 Apple TV 的可行方案。"
entrance: open
order: 65
---

# 免费智能电视与电视盒子 VPN

[English](free-vpn-tv.md)

在 Android TV、Google TV（Android 10+）和 Fire TV（Fire OS 8+）上，您可以直接免费安装 **Workbench VPN**，无需账号。在 Samsung（Tizen）、LG（webOS）、Apple TV（tvOS）和 Roku 上无法安装本应用，请使用下方介绍的 HDMI 投屏、路由器或其他方案。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.zh-CN.html">下载 Proxy Workbench</a></p>

## 如何在 Android TV、Google TV 或 Fire TV 上安装

1. 在电视的 **设置 → 关于** 中查看系统版本（[品牌指南](tv-brands.zh-CN.md)）。需要 Android 10 及以上，或 Fire OS 8 及以上（[Fire TV 指南](fire-tv.zh-CN.md)）。
2. 通过电视浏览器/Downloader 从[下载页面](https://proxyworkbench.com/download.zh-CN.html)获取 APK（`android-arm64.apk`；若被拒绝请用 `android-armv7.apk`），也可用 U 盘或从 Android 手机通过 **通过 Wi-Fi 分享** 传输（[详情](android-tv.zh-CN.md)）。
3. 解锁开发者选项（在版本号/设备名称上连按 7 次 **确定**），并为浏览器、Downloader 或文件管理器允许安装未知应用。
4. 安装并打开 **Workbench VPN**。焦点默认在 **连接** 上：按 **确定**，选择 **了解并连接** 或 **不使用他人的服务器**，然后确认 Android 的 VPN 提示。
5. 安装完成后关闭安装未知应用权限。如果希望重启后自动开启常开 VPN，请打开 **更多 → 自动开启**。

免费服务器由陌生人运行，观看视频时可能断线，请勿通过它们登录敏感账号（[它安全吗？](is-it-safe.zh-CN.md)）。如需每天稳定观看，[自己的服务器](own-server.zh-CN.md)更合适。

## 能安装到 Samsung、LG 或 Apple TV 上吗？

不能。家用 Samsung（Tizen）、LG（webOS）、Apple TV（tvOS）、Roku、VIDAA 和 Titan OS 机型无法运行 Android APK。请改用电脑 HDMI 连接或全屏镜像、连接[自己服务器](tv-console-router.zh-CN.md)的路由器、Linux [家庭网关](home-gateway.zh-CN.md)，或在 tvOS 17+ 上使用 App Store 中的免费 VPN（[Samsung 和 LG](tv-samsung-lg.zh-CN.md)、[Apple TV](apple-tv.zh-CN.md)）。

## 我的电视盒子适合哪个 APK 文件？

请先尝试 `android-arm64.apk`。如果电视或盒子提示不兼容，请从同一[下载页面](https://proxyworkbench.com/download.zh-CN.html#android)安装 `android-armv7.apk`。

## 从手机视频播放器投屏会走手机的 VPN 吗？

通常不会。视频播放器内的投屏或 AirPlay 按钮会让电视直接加载视频，绕过手机的 VPN。请改用全屏镜像，或用 HDMI 将电脑连到电视（部分付费服务会阻止镜像）。

## 如果还是不行

- **APK 无法安装。** 请确认系统为 Android 10 或更高版本，并尝试 `android-armv7.apk`。
- **没有出现 Android VPN 提示框。** 部分电视盒子移除了系统 VPN 对话框。请改用 HDMI 线或路由器。
- **停止手动代理共享后电视断网。** 请在电视网络设置中关闭手动代理。
- **免费服务器看视频卡顿或停止。** 请切换到其他国家，或使用[自己的服务器](own-server.zh-CN.md)。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
