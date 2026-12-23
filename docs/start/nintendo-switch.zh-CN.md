---
layout: guide
lang: zh-CN
title: "Nintendo Switch 和 Switch 2 通过 VPN 连接"
description: "在 Switch 网络设置中填写 Android 手机或电脑显示的地址和端口。"
entrance: open
order: 18.2
---

# Nintendo Switch 和 Switch 2 通过 VPN 连接

[English](nintendo-switch.md)

Nintendo Switch 和 Switch 2 不能安装 VPN 应用，但网络设置支持手动配置代理。请使用连接到同一网络的 Android 手机或电脑。

**要找的按钮：与电视共享 VPN**（Android）

## 使用 Android 手机

1. 在手机上通过服务器连接 **Workbench VPN**。直连模式无法共享。安装方法请看：[Android](phone-android.zh-CN.md)。
2. 打开 **更多 → 与电视共享 VPN**，然后点击 **开启共享**。屏幕上会显示地址和端口。
3. 让 Switch 或 Switch 2 连接到同一个 Wi-Fi、手机热点，或通过网线连接到同一个路由器。
4. 打开代理设置：**HOME 菜单 → 主机设置 → 互联网 → 互联网设置**。选择已保存的网络，选择 **更改设置**，然后将 **代理设置** 设为 **开启**。如果 Switch 和 Switch 2 的系统更新导致菜单名称略有不同，请打开已保存网络的设置并查找 **代理**。
5. 在 **服务器** 中输入手机显示的地址，在 **端口** 中输入端口。将 **自动验证** 保持为 **关闭**。选择 **保存**，然后选择 **确定**。
6. 连接到网络或启动连接测试。手机会询问这台设备是不是您的，点击 **允许**。然后在主机上再次运行测试。

## 使用电脑

1. 在电脑上打开 Proxy Workbench，在左侧选择 **互联网**。还没有安装应用？请先[下载](https://davidvoitenko.github.io/proxy-workbench/download.zh-CN.html)，再[按说明安全地打开它](../program/download-warnings.md#if-your-system-warns-about-a-download)。点击 **连接**。
2. 点击 **手机和其他设备**，再点击 **电视和游戏机**、**游戏机，或可设置代理的电视**，然后点击 **显示地址和端口**。
3. 在 Switch 或 Switch 2 的 **代理设置** 中输入该地址和端口，然后保存。
4. 在主机上运行连接测试。在电脑上点击 **是，允许**，然后再次运行测试。

## 哪些流量会经过 VPN，以及如何恢复

- Nintendo eShop、更新、下载和视频会通过 VPN。
- 在线游戏大多使用 UDP，会绕过代理。要让这类流量经过 VPN，您需要使用带有[自己的服务器](i-have-a-key.zh-CN.md)的路由器。另请参阅[电视、游戏机或路由器](tv-console-router.zh-CN.md)。
- 手机上的授权只在当前会话中有效。如果 VPN 或 Wi-Fi 断开，共享会自动停止。
- 共享停止或电脑关机后，主机将无法上网。请将 **代理设置** 改回 **关闭** 并保存。

## 如果设置后没有效果

- **手机或电脑没有弹出询问。** 主机必须和手机或电脑连接在同一个家庭网络中。访客网络会隔开设备。如果电脑询问是否允许传入连接，请允许。
- **刚才还能用，后来不行了。** 路由器可能给手机或电脑分配了新地址，也可能是手机停止了共享。请检查地址并重新填写。
- **eShop 能打开，在线游戏不能用。** 游戏流量会通过 UDP 绕过代理。在线游戏需要路由器。

没有成功？请询问 AI，或写信给[项目支持](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
