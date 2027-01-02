---
layout: guide
lang: zh-CN
title: "把手机的 VPN 共享给另一部手机或电脑"
description: "通过 USB 数据线或代理将 Android VPN 共享给另一部手机或电脑，以及 iPhone 可用的三种方法。"
entrance: open
order: 2.25
---

# 把手机的 VPN 共享给另一部手机或电脑

[English](share-from-phone.md)

您的手机正在运行 VPN，想把它共享给另一部手机或电脑，或者您尝试从 iPhone 共享但没有成功。

## 从 Android 共享给另一部手机

1. 在第一部 Android 手机上，让 Workbench VPN 通过服务器连接。直连模式无法共享。
2. 开启手机热点，或让两部手机连接到同一个 Wi-Fi 网络（不要用访客 Wi-Fi）。
3. 打开 **更多 → 共享 VPN**，然后点按 **开启共享**。界面会显示二维码、**地址** 和 **端口**（通常为 `8899`）。
4. 在第二部手机上扫描二维码：
   - 安装了 Workbench VPN 的 Android 手机：点按 **通过这部手机连接**。所有应用都会经由第一部手机上网；如果服务器支持 UDP，通话和游戏也可以经由第一部手机正常连接。
   - iPhone：打开设置页面，复制 `/proxy.pac` 地址，然后打开 设置 → Wi-Fi → i → 配置代理 → 自动，并将其粘贴到 URL 中（也可以手动填写 **地址** 和 **端口**）。
   - 未安装应用的 Android 手机：打开该 Wi-Fi 网络的设置，选择手动代理，填写 **地址** 和 **端口**。
5. 在第二部手机上尝试打开一个网站。在第一部 Android 手机上点按 **允许**，然后刷新第二部手机上的页面。

使用手动代理设置或 `/proxy.pac` 时，忽略代理的应用可能会暴露您的真实地址。使用完毕后请恢复原来的代理设置。

## 从 Android 通过 USB 或 Wi-Fi 共享给电脑

标准的 [Android 热点和 USB 网络共享](https://support.google.com/android/answer/9059108)会跳过 VPN 应用（[VpnService](https://developer.android.com/reference/android/net/VpnService)）。请改用 **共享 VPN**：

1. 在 Android 手机上让 Workbench VPN 通过服务器连接。
2. 如果使用 USB 数据线（Windows、Linux，或支持 USB 以太网的 macOS），请先连接数据线，并在 Android 网络设置中开启 USB 网络共享。如果无线使用，请开启热点或连接同一个 Wi-Fi。
3. 打开 **更多 → 共享 VPN**，点按 **开启共享**。应用会显示本地 **地址**、**端口**（通常为 `8899`）和 `/proxy.pac` 链接。
4. 在电脑上填入该 `/proxy.pac` URL，或手动设置 HTTP/HTTPS **地址** 和 **端口**（登录名和密码留空）：Windows（设置 → 网络和 Internet → 代理）、macOS（系统设置 → 网络 → 详细信息 → 代理）、Linux 网络设置，或单独在某个程序里设置。
5. 在电脑上打开任意网站，然后在 Android 手机上点按 **允许**。

只有支持代理的应用才会通过手机发送 TCP 流量。使用 UDP 的游戏和忽略代理的应用可能会暴露您的真实地址。使用完毕后请恢复原来的代理设置。如果共享中断，VPN 恢复后手机会尝试自动重新开启。热点地址变化后，可能需要重新允许一次。

## 如果您使用的是 iPhone，有三种方法

iOS 的[个人热点](https://support.apple.com/en-us/111785)会直接共享移动数据，不会把第三方 VPN 应用转给其他设备。请改用以下三种方法之一：

1. 只用 iPhone 的个人热点提供互联网，然后在[电脑上运行 Proxy Workbench](connect.zh-CN.md)，或在 [Android 上运行 Workbench VPN](phone-android.zh-CN.md)。
2. 在同一 Wi-Fi 下的[电脑上运行 Proxy Workbench](phone-iphone.zh-CN.md)，将 VPN 共享给 iPhone 和其他设备（或使用 [Linux 家庭网关](home-gateway.zh-CN.md)）。
3. 在[路由器](home-router.zh-CN.md)上配置连接到[您自己的服务器](i-have-a-key.zh-CN.md)，并在每台设备上检查连接。

## 如果没有成功

- Android 手机没有弹出允许提示。请在点按 **开启共享** 前先开启 USB 网络共享或热点，并避开会隔离设备的访客 Wi-Fi。
- 停止共享后上不了网。请在第二部手机或电脑上恢复原来的代理设置。
- 隐私提醒。请勿通过陌生人的免费服务器输入密码或打开银行网站（[是否安全？](is-it-safe.zh-CN.md)）。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
