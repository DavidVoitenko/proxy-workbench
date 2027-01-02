---
layout: guide
lang: zh-CN
title: "Android 热点不会共享 VPN"
description: "为什么普通 Android 热点会绕过 VPN，以及如何把 Workbench VPN 共享给笔记本、平板、电视或游戏机。"
entrance: open
order: 2.2
---

# Android 热点不会共享 VPN

[English](android-hotspot-vpn.md)

标准 Android 会把热点流量直接发送给移动运营商，并绕过所有 VPN 应用（[Android 热点](https://support.google.com/android/answer/9059108)、[VpnService](https://developer.android.com/reference/android/net/VpnService)）。这就是连接到您热点的设备仍会看到您原本的地址的原因。要让它们也经过 VPN，请在 **Workbench VPN** 中开启 **共享 VPN**。

开启热点后，**Workbench VPN** 主界面会显示这行文字：**“您正在共享网络。这些设备的流量会绕过 VPN。”**

**需要的按钮：共享 VPN**（在 Android 上）

## 如何在 Android 上共享 VPN

1. 通过服务器连接 **Workbench VPN**。不使用服务器的模式无法共享。
2. 开启手机热点，或让两台设备连接到同一个 Wi-Fi 网络。
3. 在首页点按 **把 VPN 共享给电视**（或打开 **更多 → 共享 VPN**），再点按 **开启共享**。界面会显示二维码、**地址** 和 **端口**（通常是端口 `8899`）。
4. 将另一台设备连接到同一个热点或 Wi-Fi，并进行设置：
   - **手机或平板：** 用相机扫描二维码，会打开一个包含步骤和复制按钮的设置页面。在 iPhone 和 iPad 上，打开 **设置 → 无线局域网 → i → 配置代理 → 自动**，填入该页面上的 `/proxy.pac` 地址。在另一台安装了 **Workbench VPN** 的 Android 手机上，点按 **通过这部手机连接**。
   - **电脑、电视或游戏机：** 打开网络设置，选择手动代理，填入手机上显示的 **地址** 和 **端口**。用户名和密码留空。
5. 当另一台设备实际通过代理打开网站时，第一台手机会询问这是否是您的设备。点按 **允许**。

打开设置页面或 `/proxy.pac` 不会触发确认提示。每台已允许的设备仅在本次会话期间有效。

## 哪些流量会经过 VPN

- 通过代理设置（电脑、iPhone、iPad、电视、游戏机）：浏览器、视频和下载会经过手机（仅 TCP）。大多数基于 UDP 的在线游戏以及忽略代理设置的应用会绕过它。
- **在另一台安装了 Workbench VPN 的 Android 手机上：** 所有应用都会经过第一台手机；如果当前服务器支持 UDP，通话和 UDP 游戏也会经过。
- **Android TV 或电视盒子：** 建议[直接在电视上安装 Workbench VPN](android-tv.zh-CN.md)。

更多详情和排查方法：[电视、游戏机或路由器：使用 Android 手机](tv-console-router.zh-CN.md#使用-android-手机)。

## 结束使用时

1. 点按单个设备旁边的 **断开**，或在 Android 上点按 **关闭共享** 全部停止。如果 VPN 或 Wi-Fi 断开，共享也会自动停止。
2. 在另一台设备上把手动或自动代理改回 **关闭**，否则它会无法上网。

不要通过陌生人的免费服务器打开银行网站或输入密码（[它安全吗？](is-it-safe.zh-CN.md)）。

如需连接第二部手机、通过 USB 数据线连接电脑、将手机用作代理，或使用 iPhone 的三种方式，请参阅[将手机 VPN 共享给另一部手机或电脑](share-from-phone.zh-CN.md)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
