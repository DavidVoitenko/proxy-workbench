---
layout: guide
lang: zh-CN
title: "电视、游戏机或路由器"
description: "让电视、PlayStation、Switch、Xbox、Apple TV 或家里的所有设备通过 VPN 连接。"
entrance: open
order: 16
---

# 电视、游戏机或路由器

[English](tv-console-router.md)

游戏机或电视不一定能安装 VPN。代理是手机或电脑的一个地址，可通过 VPN 转发网页流量。您可以借助电脑、Android 手机或路由器来连接。请在下面找到您的设备。

| 设备 | 可用方法 | 电脑需要一直开着吗？ |
| --- | --- | --- |
| [PlayStation（PS5、PS4）](playstation.zh-CN.md)、[Nintendo Switch 和 Switch 2](nintendo-switch.zh-CN.md)、可设置代理的电视 | Android 手机或电脑提供的地址和端口 | 需要（或使用手机） |
| [Android 8 以下的旧手机](#old-phone) | 电脑提供的地址和端口 | 需要 |
| [Android TV、Google TV、电视盒子、Fire TV](android-tv.zh-CN.md) | 直接在电视上安装我们的应用 | 不需要 |
| [Xbox（Series X、Series S、One）](xbox.zh-CN.md) | Windows 11 24H2+ 上一键开启临时 Wi-Fi、Windows 移动热点或网线连接、路由器，或[有线 Linux 网关](home-gateway.zh-CN.md) | 需要，或使用路由器 / Linux |
| [Apple TV（tvOS）](apple-tv.zh-CN.md) | 免费的 App Store 应用（tvOS 17+）、[有线 Linux 网关](home-gateway.zh-CN.md)、路由器、AirPlay 镜像整个屏幕或 HDMI 线 | 不需要（应用/路由器）/ Linux |
| [不带 Android 的电视（Samsung、LG）](tv-samsung-lg.zh-CN.md) | HDMI 线、镜像整个屏幕、路由器或[有线 Linux 网关](home-gateway.zh-CN.md)（只有少数机型可设置代理） | 需要，或使用路由器 / Linux |
| 家里所有设备 | 路由器和自己的服务器，或[有线 Linux 网关](home-gateway.zh-CN.md) | 不需要（路由器）/ Linux |

按设备查看简短指南：[PlayStation](playstation.zh-CN.md) · [Nintendo Switch](nintendo-switch.zh-CN.md) · [Xbox](xbox.zh-CN.md) · [Apple TV](apple-tv.zh-CN.md) · [Android TV、Fire TV、Apple TV、Samsung 和 LG](android-tv.zh-CN.md) · [家庭 VPN 网关](home-gateway.zh-CN.md) · [我的电视适合哪种方式](tv-brands.zh-CN.md) · [Fire TV Stick](fire-tv.zh-CN.md) · [Samsung 和 LG](tv-samsung-lg.zh-CN.md)。

## PlayStation、Nintendo Switch 或可设置代理的电视（使用电脑）

1. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有安装应用？请先[下载](https://proxyworkbench.com/download.zh-CN.html)，再[按说明安全地打开它](../program/download-warnings.md#if-your-system-warns-about-a-download)。点击 **连接**。
2. 点击 **所有方式与设置 → 连接手机、电视、游戏机或路由器**，再点击 **电视和游戏机**，然后点击 **游戏机，或可设置代理的电视**。
3. 点击 **显示地址和端口**。此页面会显示 **地址** 和 **端口**（通常为 `8888`、`8080` 或 `3128`）。在没有密码的公共 Wi-Fi 上，应用会先询问，因为其他人也在使用该网络。
4. 在游戏机或电视上打开网络设置，选择家庭网络，启用代理服务器并输入此地址和端口。用户名和密码留空。
5. 在游戏机上启动网络检查。第一次可能会失败。电脑会询问这台设备是不是您的，点击 **是，允许**。
6. 再次启动游戏机上的网络检查。

电脑会在设备旁显示 **现在可以通过此电脑连接。** 最多可同时供 8 台设备使用；重启后，只要仍连接到同一家庭网络，访问权限就会保留。点击设备旁的 **移除** 或点击 **全部关闭** 即可停止。设备只能访问互联网，无法访问电脑本身或家中其他网络设备。

商店、视频和下载会通过电脑连接。在线游戏大多会绕过代理，需要使用路由器。电脑关机后，也请关闭游戏机上的代理，否则游戏机无法上网。

<a id="old-phone"></a>

## Android 8 以下的旧手机

1. 在电脑上按上述第 1 至第 3 步获取 **地址** 和 **端口**。
2. 在手机上打开 **设置 → Wi-Fi**（或 **网络和互联网 → Wi-Fi**）。长按家庭 Wi-Fi 网络或点按其设置图标，选择 **修改网络**。
3. 打开 **高级选项**，将 **代理** 设为 **手动**，输入电脑上的 **地址** 和 **端口**，然后点按 **保存**。
4. 在手机浏览器中打开任意网页。第一次可能会失败。在电脑上点击 **是，允许**，然后刷新手机网页。

部分应用会忽略 Wi-Fi 代理并绕过电脑。电脑关机或离开家时，请在同一 Wi-Fi 设置中将 **代理** 改回 **无**，否则手机在该网络下将无法上网。

## 使用 Android 手机

Android TV、Google TV 或电视盒子可以直接在电视上安装 Workbench VPN。如果是 PlayStation、Switch、带有代理菜单的其他电视，或平板电脑，只要它们连接到同一 Wi-Fi 或手机热点，就可以使用手机共享出来的 VPN（[为什么普通热点会跳过 VPN](android-hotspot-vpn.zh-CN.md)）：

1. 在手机上通过服务器连接 Workbench VPN。直连模式无法共享。
2. 在首页点按 **把 VPN 共享给电视**（或打开 **更多 → 共享 VPN**），再点按 **开启共享**。页面会显示 **地址** 和 **端口**（通常为 `8899`）。
3. 在电视、游戏机或平板上打开网络设置，连接到同一 Wi-Fi 或热点，选择手动代理并输入该地址和端口。用户名和密码留空。
4. 设备连接后，手机会询问这是不是您的设备。点按 **允许**。该设备会显示在 **已允许的设备** 下，并且只在本次会话中获准连接。

在电视或游戏机上设置代理后，商店、视频和下载会通过手机连接（仅 TCP），而在线游戏和忽略设备代理的应用会绕过手机。VPN 或 Wi-Fi 断开时，共享会自动停止；您也可以随时点按已允许设备旁的 **断开**，或点按 **关闭共享**。之后请关闭电视或游戏机上的代理，以便恢复上网。

## 通过二维码与任何设备共享 VPN

1. 在 Android 手机上通过服务器成功连接 VPN 后，打开 **共享 VPN** 并开启共享。手机会显示二维码、本地地址和端口。
2. 在另一台设备上连接到同一 Wi-Fi 或手机热点。
3. 在手机或平板上，用相机对准二维码。页面会显示适用于这台设备的步骤，并提供可复制地址和端口的按钮。电脑、电视或游戏机没有相机：请照着手机屏幕输入地址和端口。
   - <b>iPhone 和 iPad：</b>按照 **设置 → Wi-Fi → i → 配置代理 → 自动** 的步骤，使用页面显示的 `/proxy.pac` 地址；也可以设置手动代理。
   - <b>另一部 Android 手机：</b>如有需要，直接从第一部手机下载 Workbench VPN，然后点按 **通过这部手机连接**，将这部手机添加为服务器并连接。如果第一部手机当前服务器支持 UDP，通话和在线游戏也可以通过它正常连接。页面也会显示手动设置 Wi-Fi 代理的步骤。
   - <b>Windows、macOS 和 Linux：</b>在系统代理设置中使用自动设置脚本地址（`/proxy.pac`），或设置手动代理。
   - <b>ChromeOS、电视和游戏机浏览器：</b>手动输入地址和端口，用户名和密码留空。
4. 另一台设备实际使用代理时，第一部手机会询问这是不是您的设备。打开设置页面或 `/proxy.pac` 不会触发此询问。点按一次 **允许** 即可在本次会话中授权。

`/proxy.pac` 文件会让公开网站通过手机连接，不会退回直连；只有家庭网络地址保持直连。通过代理时，浏览器、视频和下载会经过手机，而大多数在线游戏和部分应用会忽略代理并绕过手机。另一部安装了 Workbench VPN 的 Android 手机会让所有应用的流量都经过第一部手机；如果服务器支持 UDP，还包括 UDP 通话和游戏。共享结束后，请关闭另一台设备上的代理，以便恢复上网。

## Apple TV、Samsung、LG 或 Xbox

- <b>Xbox（Series X|S、One）：</b>没有代理设置。在 Windows 11 24H2 及以上版本上，可使用 Proxy Workbench 中的 **通过 Wi-Fi 共享 VPN** 按钮（位于 **电视和游戏机** 下，需以管理员身份运行，并在游戏机上手动将 DNS 设为 `1.1.1.1` / `1.0.0.1`）；也可以使用开启了 **整台电脑** 的 Windows 移动热点、借助 Windows Internet 连接共享的网线，或使用路由器。请参阅 [Xbox 指南](xbox.zh-CN.md)。
- <b>Apple TV（tvOS）：</b>普通家用机型在 Wi-Fi 设置中没有手动代理菜单（只有通过 MDM 配置描述文件才能设置）。请参阅[Apple TV 通过 VPN 连接](apple-tv.zh-CN.md)，了解免费的 App Store 应用（tvOS 17+）、Linux 家庭网关、AirPlay 镜像、HDMI 线或路由器。
- <b>Samsung（Tizen）和 LG（webOS）：</b>普通家用机型通常没有代理菜单（只有 IP 和 DNS 设置）。用 HDMI 线连接电脑，并镜像整个屏幕。
- 视频播放器内的投屏或 AirPlay 按钮不起作用：电视会自行加载视频，绕过 VPN。请改为镜像整个屏幕（部分付费服务禁止镜像）。

## 适合有经验的用户：路由器

路由器需要[自己的服务器](i-have-a-key.zh-CN.md)。免费服务器经常停止工作，届时家里所有设备都会断网。在 **所有方式与设置 → 连接手机、电视、游戏机或路由器 → 路由器** 中，应用会为支持 WireGuard 或 OpenClash 的路由器生成文件，并说明如何使用。

## 如果设置后没有效果

- <b>手机或电脑没有弹出询问。</b>游戏机必须与手机或电脑连接到同一个家庭网络。访客网络会隔开设备。如果电脑防火墙询问是否允许传入连接，请允许。
- <b>刚才还能用，后来不行了。</b>路由器可能给电脑或手机分配了另一个地址，也可能是手机停止了共享。页面会显示当前地址，请在游戏机上重新输入。
- <b>停止后无法上网。</b>请在游戏机或电视的网络设置中关闭代理。

遇到问题？可以询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
