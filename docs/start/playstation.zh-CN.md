---
layout: guide
lang: zh-CN
title: "PlayStation：PS5 和 PS4 通过 VPN 连接"
description: "在 PlayStation 网络设置中填写 Android 手机或电脑显示的地址和端口。"
entrance: open
order: 18.1
---

# PlayStation：PS5 和 PS4 通过 VPN 连接

[English](playstation.md)

PlayStation 不能安装 VPN 应用，但网络设置支持代理。请使用连接到同一家庭网络的 Android 手机或电脑。

**要找的按钮：与电视共享 VPN**（Android）

## 使用 Android 手机

1. 在手机上通过服务器连接 **Workbench VPN**。直连模式无法共享。安装方法请看：[Android](phone-android.zh-CN.md)。
2. 打开 **更多 → 与电视共享 VPN**，然后点击 **开启共享**。屏幕上会显示地址和端口。请保持此页面打开。
3. 让 PlayStation 连接到同一个 Wi-Fi、手机热点，或通过网线连接到同一个家庭路由器。
4. 在主机上打开代理设置：
   - PS5：进入 **设置 → 网络 → 设置 → 设置互联网连接**，选择您的网络，按手柄上的 **选项** 按钮，打开 **高级设置**，然后找到 **代理服务器**。
   - PS4：进入 **设置 → 网络 → 设置互联网连接**，选择 Wi-Fi 或 LAN 网线，然后选 **自定义**。IP 地址、DHCP、DNS 和 MTU 保持自动，或选择不指定，直到出现 **代理服务器**。
   - 如果系统更新后菜单名称有所不同，请打开已保存网络的设置并查找 **代理服务器**。
5. 选择 **使用**，输入手机上显示的地址和端口。PlayStation 的代理设置没有用户名或密码栏。
6. 运行 **测试互联网连接**。手机会询问这台设备是不是您的，点击 **允许**。然后在 PlayStation 上再次运行网络测试。

## 使用电脑

1. 在电脑上打开 Proxy Workbench，在左侧选择 **互联网**。还没有安装应用？请先[下载](https://davidvoitenko.github.io/proxy-workbench/download.zh-CN.html)，再[按说明安全地打开它](../program/download-warnings.md#if-your-system-warns-about-a-download)。点击 **连接**。
2. 点击 **手机和其他设备**，再点击 **电视和游戏机**、**游戏机，或可设置代理的电视**，然后点击 **显示地址和端口**。
3. 在 PS5 或 PS4 的同一 **代理服务器** 菜单中输入该地址和端口。
4. 在 PlayStation 上运行网络测试。在电脑上点击 **是，允许**，然后在主机上再次运行测试。

## 哪些流量会经过 VPN，以及如何恢复

- PlayStation 商店、视频应用和游戏下载会通过 VPN。
- 在线游戏大多使用 UDP，会绕过代理。要让这类流量经过 VPN，您需要使用带有[自己的服务器](i-have-a-key.zh-CN.md)的路由器。另请参阅[电视、游戏机或路由器](tv-console-router.zh-CN.md)。
- 手机上的授权只在当前会话中有效。如果 VPN 或 Wi-Fi 断开，共享会自动停止。
- 共享停止或电脑关机后，PlayStation 将无法上网。请在同一个网络菜单中把 **代理服务器** 改回 **不使用**。

## 如果设置后没有效果

- **手机或电脑没有弹出询问。** 主机必须和手机或电脑连接在同一个家庭网络中。访客网络会隔开设备。如果电脑询问是否允许传入连接，请允许。
- **刚才还能用，后来不行了。** 路由器可能给手机或电脑分配了新地址，也可能是手机停止了共享。请检查地址并重新填写。
- **商店能打开，在线游戏不能用。** 游戏流量会通过 UDP 绕过代理。在线游戏需要路由器。

没有成功？请询问 AI，或写信给[项目支持](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
