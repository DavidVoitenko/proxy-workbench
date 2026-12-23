---
layout: guide
lang: zh-CN
title: "电视、游戏机或路由器"
description: "让电视、PlayStation、Switch、Xbox、Apple TV 或家里的所有设备通过 VPN 连接。"
entrance: open
order: 18
---

# 电视、游戏机或路由器

[Русский](tv-console-router.ru.md)

游戏机或电视不一定能安装 VPN。代理是手机或电脑的一个地址，可通过 VPN 转发网页流量。电脑、Android 手机或路由器都能提供帮助。请找到您的设备。

| 设备 | 可用方法 | 电脑需要一直开着吗？ |
| --- | --- | --- |
| [PlayStation（PS5、PS4）](playstation.zh-CN.md)、[Nintendo Switch 和 Switch 2](nintendo-switch.zh-CN.md)、可设置代理的电视 | Android 手机或电脑提供的地址和端口 | 需要（或使用手机） |
| [Android TV、Google TV、电视盒子、Fire TV](android-tv.zh-CN.md) | 直接在电视上安装我们的应用 | 不需要 |
| [Xbox（Series X|S、One）](xbox.zh-CN.md) | Windows 移动热点、Windows 网线连接或路由器 | 需要，或使用路由器 |
| [Apple TV（tvOS）](android-tv.zh-CN.md#没有-android-系统的电视samsunglg-等) | 路由器、AirPlay 镜像整个屏幕或 HDMI 线 | 需要，或使用路由器 |
| [不带 Android 的电视（Samsung、LG）](android-tv.zh-CN.md#没有-android-系统的电视samsunglg-等) | HDMI 线、镜像整个屏幕或路由器（只有少数机型可设置代理） | 需要，或使用路由器 |
| 家里所有设备 | 路由器和自己的服务器 | 不需要 |

按设备查看简短指南：[PlayStation](playstation.zh-CN.md) · [Nintendo Switch](nintendo-switch.zh-CN.md) · [Xbox](xbox.zh-CN.md) · [Android TV、Fire TV、Apple TV、Samsung 和 LG](android-tv.zh-CN.md)。

## PlayStation、Nintendo Switch 或可设置代理的电视（使用电脑）

1. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有安装应用？请先[下载](https://davidvoitenko.github.io/proxy-workbench/download.zh-CN.html)，再[按说明安全地打开它](../program/download-warnings.md#if-your-system-warns-about-a-download)。点击 **连接**。
2. 点击 **所有方式与设置 → 连接手机、电视、游戏机或路由器**，再点击 **电视和游戏机**，然后点击 **游戏机，或可设置代理的电视**。
3. 点击 **显示地址和端口**。此页面会显示 **地址** 和 **端口**（通常为 `8888`、`8080` 或 `3128`）。在没有密码的公共 Wi-Fi 上，应用会先询问，因为其他人也在使用该网络。
4. 在游戏机或电视上打开网络设置，选择家庭网络，启用代理服务器并输入此地址和端口。用户名和密码留空。
5. 在游戏机上启动网络检查。电脑会询问这台设备是不是您的，点击 **是，允许**。
6. 再次启动游戏机上的网络检查。

电脑会在设备地址旁显示 **现在可以通过此电脑连接。** 最多可同时供 8 台设备使用；重启后，只要仍连接到同一家庭网络，访问权限就会保留。点击设备旁的 **移除** 或点击 **全部关闭** 即可停止。设备只能访问互联网，无法访问电脑本身或家中其他网络设备。

商店、视频和下载会通过电脑连接（仅 TCP）。在线游戏大多使用 UDP，会绕过代理。要让这些流量也经过 VPN，需要使用路由器。电脑关机后，也请关闭游戏机上的代理，否则游戏机无法上网。

## 使用 Android 手机

Android TV、Google TV 或电视盒子可以直接在电视上安装 Workbench VPN。PlayStation、Switch、带有代理菜单的其他电视，或连接到同一 Wi-Fi 或手机热点的平板，都可以共享手机上的 VPN：

1. 在手机上连接 Workbench VPN，并通过服务器连接。直连模式无法共享。
2. 打开 **更多 → 共享 VPN**，再点按 **开启共享**。页面会显示 **地址** 和 **端口**（通常为 `8899`）。
3. 在电视、游戏机或平板上打开网络设置，连接到同一 Wi-Fi 或热点，选择手动代理并输入该地址和端口。登录名和密码留空。
4. 设备连接后，手机会询问这是不是您的设备。点按 **允许**。该设备会显示在 **已允许的设备** 下，并且只在本次会话中获准连接。

商店、视频和下载会通过手机连接（仅 TCP）。在线游戏和忽略设备代理的应用会绕过手机。VPN 或 Wi-Fi 断开时，共享会自动停止；您也可以随时点按已允许设备旁的 **断开**，或点按 **关闭共享**。之后请关闭电视或游戏机上的代理，以便恢复联网。

## 通过二维码与任何设备共享 VPN

1. 在 Android 手机上通过服务器成功连接 VPN 后，打开 **共享 VPN** 并开启共享。手机会显示二维码、本地地址和端口。
2. 在另一台设备上连接到同一 Wi-Fi 或手机热点。
3. 用另一台设备的相机对准二维码。设备会打开由手机在本地网络中提供的设置页面。页面会识别设备类型，只显示适用于该设备的步骤，并提供醒目的地址和端口复制按钮。
   - <b>iPhone 和 iPad：</b>按照 **设置 → Wi-Fi → i → 配置代理 → 自动** 的步骤，使用页面显示的 `/proxy.pac` 地址；也可以设置手动代理。
   - <b>另一部 Android 手机：</b>如有需要，直接从第一部手机下载 Workbench VPN，然后点按 **通过此手机连接**，将这部手机添加为服务器并连接。页面也会显示手动设置 Wi-Fi 代理的步骤。
   - <b>Windows、macOS 和 Linux：</b>在系统代理设置中使用自动设置脚本地址（`/proxy.pac`），或设置手动代理。
   - <b>ChromeOS、电视和游戏机浏览器：</b>手动输入地址和端口，登录名和密码留空。
4. 另一台设备实际使用代理时，第一部手机会询问这是不是您的设备。打开设置页面或 `/proxy.pac` 不会触发此询问。点按一次 **允许** 即可在本次会话中授权。

`/proxy.pac` 文件会让公开网站通过手机连接，不会退回直连；只有家庭网络地址保持直连。浏览器、视频和下载会通过手机，而大多数在线游戏和部分应用会忽略代理并绕过手机。共享结束后，请关闭另一台设备上的代理，以便恢复联网。

## Apple TV、Samsung、LG 或 Xbox

- <b>Xbox（Series X|S、One）：</b>没有代理设置。可使用启用了 **整台电脑** 的 Windows 移动热点、通过 Windows Internet 连接共享使用网线，或使用路由器。请参阅 [Xbox 指南](xbox.zh-CN.md)。
- <b>Apple TV（tvOS）：</b>面向消费者的机型在 Wi-Fi 设置中没有手动代理菜单（只有通过 MDM 配置描述文件才能设置）。可使用连接了自己的服务器的路由器、从已连接 VPN 的电脑或手机通过 AirPlay 镜像整个屏幕，或使用 HDMI 线。
- <b>Samsung（Tizen）和 LG（webOS）：</b>面向消费者的机型通常没有代理菜单（只有 IP 和 DNS 设置）。用 HDMI 线连接电脑，并镜像整个屏幕。
- 视频播放器内的投屏或 AirPlay 按钮不起作用：电视会自行加载视频，绕过 VPN。请改为镜像整个屏幕（部分付费服务禁止镜像）。

## 适合有经验的用户：路由器

路由器需要[自己的服务器](i-have-a-key.zh-CN.md)。免费服务器经常停止工作，届时家里所有设备都会断网。在 **所有方式与设置 → 连接手机、电视、游戏机或路由器 → 路由器** 中，应用会为支持 WireGuard 或 OpenClash 的路由器生成文件，并说明如何使用。

## 如果设置后没有效果

- <b>手机或电脑没有弹出询问。</b>游戏机必须与手机或电脑连接到同一个家庭网络。访客网络会隔开设备。如果电脑防火墙询问是否允许传入连接，请允许。
- <b>刚才还能用，后来不行了。</b>路由器可能给电脑或手机分配了另一个地址，也可能是手机停止了共享。页面会显示当前地址，请在游戏机上重新输入。
- <b>停止后无法上网。</b>请在游戏机或电视的网络设置中关闭代理。

遇到问题？可以询问 AI，或[联系项目](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
