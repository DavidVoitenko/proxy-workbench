---
layout: guide
lang: zh-CN
title: "电视、游戏机或路由器"
description: "让电视、PlayStation、Switch、Xbox 或家里的所有设备通过 VPN 连接。"
---
# 电视、游戏机或路由器
[English](tv-console-router.md)

电视或游戏机不一定能安装 VPN。可以借助电脑、Android 手机或路由器连接。请先找到您的设备。
| 设备 | 可用方法 | 电脑需要一直开着吗？ |
| --- | --- | --- |
| [PlayStation（PS5、PS4）](playstation.zh-CN.md)、[Nintendo Switch 和 Switch 2](nintendo-switch.zh-CN.md)、可设置代理的电视 | 使用 Android 手机或电脑提供的地址 | 需要（或手机） |
| [Android TV、Google TV、电视盒子、Fire TV](android-tv.zh-CN.md) | 直接在电视上安装我们的应用 | 不需要 |
| [Xbox](xbox.zh-CN.md)、[不带 Android 的电视（Samsung、LG）](android-tv.zh-CN.md#tvs-without-android-samsung-lg-and-others) | Windows 热点、电脑网线连接或路由器 | 需要，或使用路由器 |
| 家里所有设备 | 路由器和自己的服务器 | 不需要 |
按设备查看简短指南：[PlayStation](playstation.zh-CN.md) · [Nintendo Switch](nintendo-switch.zh-CN.md) · [Xbox](xbox.zh-CN.md) · [Android TV、Samsung 和 LG](android-tv.zh-CN.md)。

## PlayStation、Nintendo Switch 或可设置代理的电视
1. 打开 Proxy Workbench，在左侧选择 <b>互联网</b>。还没有安装应用？请先[下载](https://davidvoitenko.github.io/proxy-workbench/download.zh-CN.html)，再[按说明安全地打开它](../program/download-warnings.md#if-your-system-warns-about-a-download)。点击 <b>连接</b>。
2. 点击 <b>手机和其他设备</b>，再点击 <b>电视和游戏机</b>，然后点击 <b>游戏机，或可设置代理的电视</b>。
3. 点击 <b>显示地址和端口</b>。
4. 在游戏机上打开网络设置，选择家里的网络，启用代理服务器并填写这个地址和端口。用户名和密码留空。
5. 在游戏机上启动网络检查。电脑会询问这台设备是不是您的；点击 <b>是，允许</b>。
6. 再次启动游戏机上的网络检查。
之后，商店、视频和下载会通过电脑连接。在线游戏大多会绕过电脑；要让游戏也走 VPN，需要使用路由器。电脑关机后，也要关闭游戏机上的代理，否则游戏机就无法上网。
## 使用 Android 手机

Android TV 或电视盒子可以直接安装 Workbench VPN。PlayStation、Switch、其他电视或平板只要连接到同一 Wi-Fi 或手机热点，就可以共享手机上的 VPN：

1. 在手机上连接 Workbench VPN，并通过服务器连接。直连模式无法共享。
2. 打开 **与电视共享 VPN**，再开启共享。页面会显示本地地址和端口。
3. 在电视、游戏机或平板上打开网络设置，连接同一 Wi-Fi 或热点，选择手动代理并输入该地址和端口。登录名和密码留空。
4. 设备连接后，手机会询问这是不是您的设备。点按 **允许**。设备只在本次会话中获准连接。

商店、视频和下载会通过手机连接。在线游戏和不使用设备代理的应用会绕过手机。VPN 或 Wi-Fi 断开时，共享会自动停止；您也可以随时断开任何已允许的设备。之后请关闭电视或游戏机上的代理，以便恢复联网。

## 其他电视或 Xbox
- 用 HDMI 线把电脑连接到电视，然后在电脑上播放视频。
- 视频里的投屏按钮不起作用：电视会绕过 VPN，自己加载视频。请镜像整个屏幕。
- Xbox 没有代理设置，只能通过路由器连接。
## 进阶：路由器
路由器需要连接[自己的服务器](i-have-a-key.zh-CN.md)。免费服务器经常停止工作，家里所有设备可能都会因此断网。在 <b>手机和其他设备 → 路由器</b> 中，应用可以为支持 WireGuard 或 OpenClash 的路由器生成配置文件，并告诉您如何使用。
## 如果设置后没有效果
- <b>电脑没有弹出询问。</b> 游戏机必须与电脑连接在同一个家庭网络中。访客网络会隔开设备。如果电脑询问是否允许传入连接，请允许。
- <b>刚才还能用，后来不行了。</b> 路由器可能给电脑分配了新地址。页面会显示新地址，请在游戏机上重新填写。
