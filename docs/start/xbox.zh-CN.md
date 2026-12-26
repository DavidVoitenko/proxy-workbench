---
layout: guide
lang: zh-CN
title: "Xbox 通过 VPN 连接：热点、网线或路由器"
description: "Xbox 没有代理设置。可用方法：Windows 热点、电脑网线共享或路由器。"
entrance: open
order: 19
---

# Xbox 通过 VPN 连接：热点、网线或路由器

[English](xbox.md)

Xbox Series X|S 和 Xbox One 的网络菜单没有代理设置。在 **设置 → 常规 → 网络设置 → 高级设置** 中，只有 IP、DNS、备用 MAC 地址、备用端口和 QoS 标记。您无法输入手机或电脑显示的地址和端口。请使用开启整台电脑 VPN 的 Windows 电脑，或使用路由器。

<b>所需设备：</b>一台 Xbox Series X|S 或 Xbox One，以及一台运行 Proxy Workbench 的 Windows 电脑，或一台配置了您自己的服务器的路由器。

**需要的按钮：整台电脑**

## 在 Windows 电脑上开启移动热点

1. 在 Windows 电脑上打开 Proxy Workbench，在左侧选择 **互联网**。还没有安装应用？请先[下载](https://proxyworkbench.com/download.zh-CN.html)，再[按说明安全地打开它](../program/download-warnings.md#if-your-system-warns-about-a-download)。点击 **连接**。
2. 打开 **所有方式与设置**，然后开启 **整台电脑**。Windows 询问是否允许时，点击 **是**，等待出现 **所有浏览器和应用**。另请参阅[选择哪些内容通过 VPN 连接](whole-computer.zh-CN.md)。
3. 在 Windows 中打开 **设置 → 网络和 Internet → 移动热点**。选择要共享的网络连接，选择 Wi-Fi，记下网络名称和密码，然后开启移动热点。
4. 在 Xbox 上按 Xbox 按钮，打开 **个人资料和系统 → 设置 → 常规 → 网络设置**，然后连接到 Windows 的 Wi-Fi 网络。

某些 Windows 版本会直接共享物理 Wi-Fi 或以太网适配器，而不是 VPN 隧道。请检查 Xbox 商店或应用是否显示 VPN 所在国家/地区。如果 Xbox 仍显示您平时的地址或所在地区，请使用下方的以太网网线方法或路由器。

## 用网线连接 Windows 电脑

1. 用以太网网线将 Xbox 连接到 Windows 电脑。在 Proxy Workbench 中保持 **整台电脑** 开启。
2. 在 Windows 中按 Win+R，输入 `ncpa.cpl` 并按 Enter。打开正在使用的 VPN 网络适配器的 **属性**，进入 **共享** 选项卡，允许其他网络用户通过此电脑的 Internet 连接上网，然后选择连接 Xbox 的以太网适配器。
3. 在 Xbox 上打开 **个人资料和系统 → 设置 → 常规 → 网络设置 → 高级设置**。将 IP 设置和 DNS 设置保持为 **自动**。

## 使用路由器

这是 Xbox 最可靠的连接方式，而且电脑可以关机。您需要[自己的服务器](i-have-a-key.zh-CN.md)。在 Proxy Workbench 中打开 **所有方式与设置 → 连接手机、电视、游戏机或路由器 → 路由器**，然后保存 WireGuard 或 OpenClash 配置文件。另请参阅[电视、游戏机或路由器](tv-console-router.zh-CN.md)和[路由器设置](../phone/other-devices.md#router)。

如果您有一台常开并通过网线连接路由器、且装有 Docker 的 Linux 电脑，也可以使用[家庭 VPN 网关](home-gateway.zh-CN.md)：无需修改路由器，只需将 Xbox 的 IP、网关和 DNS 指向该容器即可。通过 UDP 进行在线游戏和语音聊天时，使用自己的服务器仍比免费服务器更稳定。

## Xbox 云游戏

根据 [Microsoft 的要求](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming)，云游戏至少需要 20 Mbps 下载速度（1080p 最高需 18 Mbps，1440p 最高需 30 Mbps），并通过以太网或 5 GHz Wi-Fi 保持低延迟和低丢包。在电脑上检查[网速和地址](check-connection.zh-CN.md)；在 Android 上打开 **更多 → 游戏和通话** 和 **更多 → 网速和地址**（[Android](phone-android.zh-CN.md)）。免费服务器很少能维持稳定串流，请使用[自己的服务器](i-have-a-key.zh-CN.md)。

## 如何确认连接正常

在 Xbox 的网络设置中运行 **测试网络连接**，然后打开商店或视频应用。如果商店或服务显示 VPN 所在国家/地区，而不是您平时的地址，说明流量正在通过 VPN。

## 哪些流量会经过 VPN，以及如何恢复

- Windows 隧道或路由器转发 Xbox 流量时，商店、视频应用和下载会通过 VPN。
- 在线游戏和派对语音聊天使用 UDP。免费服务器上的 UDP 可能较慢，也可能导致 NAT 类型严格。要通过 UDP 在线游戏，最可靠的选择是使用带有自己服务器的路由器。
- Xbox 没有可关闭的代理设置。使用完毕后，请关闭 Windows 移动热点或 Internet 连接共享，并让 Xbox 重新连接到平时使用的家庭 Wi-Fi 或路由器。

## 如果设置后没有效果

- <b>Xbox 仍显示您平时的地址。</b>Windows 移动热点可能绕过了 VPN 适配器。请通过 VPN 适配器使用以太网网线共享，或改用路由器。
- <b>在线游戏或语音聊天无法使用。</b>这通常与免费服务器上的 UDP 或 NAT 有关。请尝试其他服务器，或在路由器上使用自己的服务器。
- <b>拔掉网线后没有网络。</b>让 Xbox 重新连接到家庭 Wi-Fi，并确认 IP 设置和 DNS 设置为 **自动**。

遇到问题？请询问 AI，或在[项目讨论区留言](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
