---
layout: guide
lang: zh-CN
title: "Android TV、Google TV、电视盒子、Apple TV、Samsung 和 LG"
description: "如何在 Android TV、Google TV 和 Fire TV 上安装应用，以及 Apple TV、Samsung 和 LG 电视有哪些可用方法。"
entrance: open
order: 20
---

# Android TV、Google TV、电视盒子、Apple TV、Samsung 和 LG

[Русский](android-tv.zh-CN.md)

在 Android TV、Google TV、电视盒子和 Fire TV（支持安装 APK 的设备）上，可以直接在电视上安装应用。对于没有 Android 系统的电视和 Apple TV，可以使用路由器、全屏镜像、HDMI 线，或电视提供的代理设置。

不确定您的电视是什么系统？请参阅[哪种方法适合我的电视](tv-brands.zh-CN.md)。Fire TV Stick 请参阅 [Fire TV](fire-tv.zh-CN.md)（需要 Fire OS 8 或更新版本）。Tizen 和 webOS 请参阅 [Samsung 和 LG](tv-samsung-lg.zh-CN.md)。

**需要的按钮：连接**

## 在 Android TV、Google TV、电视盒子或 Fire TV 上

需要 Android 10 或更新版本。请下载 `android-arm64.apk`。如果电视无法安装，再试试 `android-armv7.apk`。请参阅[如何选择文件](../phone/personal-vpn-android.md#which-file-to-take)。

### 如何将 APK 传到电视

- **通过电视上的浏览器或 Downloader。** 在电视上打开浏览器或 Downloader 应用，进入[下载页面](https://proxyworkbench.com/download.zh-CN.html)，下载 Android APK。
- **使用 U 盘。** 在电脑上下载 APK，复制到 U 盘，将 U 盘插入电视，再用文件管理器打开文件。
- **通过 Android 手机的 Wi-Fi 分享功能。** 在手机上打开 **Workbench VPN**，点按 **更多 → 分享应用 → 无法打开 GitHub？ → 通过 Wi-Fi 分享**。在连接同一 Wi-Fi 的电视浏览器或 Downloader 中打开手机显示的地址，输入数字代码，即使没有互联网也能下载 APK。

### 允许安装并用遥控器连接

菜单名称可能因系统版本略有不同。

- 在 Android TV 和 Google TV 上，打开 设置 → 系统 → 关于（较旧版本的 Android TV：设置 → 设备偏好设置 → 关于），选中 Android TV OS 版本号（或版本号），然后按 7 次确定键以解锁开发者选项。接着打开 设置 → 应用 → 安全性和限制（或 特殊应用权限 → 安装未知应用），允许浏览器、Downloader 或文件管理器安装应用。
- 在 Fire TV 上，打开 设置 → 我的 Fire TV（或 设备和软件）→ 关于，在设备名称上按 7 次选择键以解锁开发者选项，按返回键，打开开发者选项，然后为 Downloader 或浏览器开启 安装未知应用（或 来自未知来源的应用）。

1. 安装 APK，然后从电视的应用列表中打开 **Workbench VPN**。
2. 亮色边框表示当前选中的项目。最初选中的是大号 **连接** 按钮，按 **确定**。
3. 使用方向键选择 **了解并连接** 或 **不使用他人的服务器**，然后确认 Android VPN 权限提示。按返回键回到上一屏；在最后一行下方按向下键可移到屏幕底部的标签页。
4. 安装完成后，关闭浏览器或 Downloader 的安装未知应用权限。
5. 如需电视重启后自动启动 VPN，打开 **更多 → 自动开启**，并在 Android 设置中开启始终开启的 VPN。

应用直接在电视上运行时，应用商店、视频、下载和应用都会通过 VPN。**更多 → 使用 VPN 的应用**中关闭的应用会直接连接。所选服务器支持 UDP 时，在线游戏也可以通过 UDP 连接。

如果不想安装应用，Android TV 和 Google TV 也可以在 设置 → 网络和互联网 → 当前 Wi-Fi 网络 → 代理设置 → 手动 中设置手动代理。按照[电视、游戏机或路由器](tv-console-router.zh-CN.md)中的说明，从手机或电脑分享 VPN，不过直接在电视上安装应用更好。

## 没有 Android 系统的电视：Samsung、LG 等

多数家用 Samsung（Tizen）和 LG（webOS）电视的网络设置中没有代理选项，只有 IP 和 DNS 设置。只有部分旧款或商用型号提供手动代理。

- **Apple TV（tvOS）。** 家用 Apple TV 型号在 Wi-Fi 或网络设置中没有手动代理菜单（tvOS 只能通过 MDM 或 Apple Configurator 配置描述文件设置代理）。可以使用免费的 App Store VPN 应用（tvOS 17 或更新版本）、家庭网关、路由器、AirPlay 全屏镜像或 HDMI 线。请参阅 [Apple TV 通过 VPN 连接](apple-tv.zh-CN.md)。
- **如果电视提供代理设置。** 可以从 Android 手机（**更多 → 共享 VPN**）或电脑（**所有方式与设置 → 连接手机、电视、游戏机或路由器 → 电视和游戏机**）分享 VPN。在电视的代理菜单中填写地址和端口，用户名和密码留空，然后点按 **允许**。通过代理访问的应用商店、视频和下载会走 VPN（仅 TCP）；使用 UDP 的在线游戏以及忽略电视代理的应用不会走 VPN。停止分享后，请关闭电视上的代理，否则电视将无法上网。
- **HDMI 线或全屏镜像。** 用 HDMI 线将运行 Proxy Workbench 的电脑连接到电视，然后在电脑上播放视频。视频播放器里的投屏或 AirPlay 按钮不起作用，因为电视会绕过 VPN，自己加载视频。请镜像整个屏幕（某些付费服务不允许镜像）。
- **Linux 上的家庭网关。** 如果您有一台常开、通过网线连接路由器并安装了 Docker 的 Linux 电脑，可以运行[全家共享 VPN](home-gateway.zh-CN.md)，无需改动路由器，只需在 Samsung、LG 或 Apple TV 上填写 IP、网关和 DNS。
- **路由器。** 支持 WireGuard 或 OpenClash 并连接[自己的服务器](i-have-a-key.zh-CN.md)的路由器，无需让电脑一直开着。请参阅[电视、游戏机或路由器](tv-console-router.zh-CN.md)。

## 如果没有成功

- **APK 无法安装。** 试试 `android-armv7.apk`，并确认设备运行的是 Android 10 或更新版本。
- **电视盒子没有显示 Android VPN 权限提示。** 有些电视盒子移除了此对话框，应用会提示您。请改用 HDMI 线或路由器。
- **Samsung、LG 或 Apple TV 没有代理菜单。** 普通家用 Tizen、webOS 和 tvOS 型号没有此选项很常见。请使用路由器、全屏镜像或 HDMI 线。
- **停止分享后电视无法上网。** 在电视的网络设置中关闭手动代理。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
