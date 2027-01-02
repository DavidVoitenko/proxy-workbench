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

Xbox Series X|S 和 Xbox One 的网络菜单没有代理设置。在 **设置 → 常规 → 网络设置 → 高级设置** 中，只有 IP、DNS、备用 MAC 地址、备用端口和 QoS 标记。您无法输入手机或电脑显示的地址和端口。请使用为整台电脑开启 VPN 的 Windows 电脑，或使用路由器。

<b>所需设备：</b>一台 Xbox Series X|S 或 Xbox One，以及一台运行 Proxy Workbench 的 Windows 电脑，或一台配置了自己服务器的路由器。

**需要的按钮：整台电脑**

## 在 Windows 电脑上开启移动热点

在 Windows 11 24H2 或更高版本上，Proxy Workbench 可以一键开启带 VPN 的临时 Wi-Fi 网络：

1. 关闭 Proxy Workbench，然后以管理员身份运行。
2. 通过服务器连接，开启 **整台电脑** 和 **始终隐藏我的地址**，并移除所有应用例外。
3. 打开 **所有方式与设置 → 连接手机、电视、游戏机或路由器 → 电视和游戏机**，点击 **通过 Wi-Fi 共享 VPN**。
4. 在 Xbox 上使用新密码连接显示的 Wi-Fi 网络，并在游戏机的网络设置中手动将 DNS 设为 `1.1.1.1` 和 `1.0.0.1`。
5. 使用完毕后，点击 **关闭 Wi-Fi 共享并恢复设置**，并在 Xbox 上恢复之前的 DNS 设置。共享期间，如果 VPN 中断，游戏机将无法联网。

在较旧的 Windows 版本上，可以尝试手动开启系统自带的移动热点：

1. 在 Windows 电脑上打开 Proxy Workbench，在左侧选择 **互联网**。还没有安装应用？请先[下载](https://proxyworkbench.com/download.zh-CN.html)，再[按说明安全地打开它](../program/download-warnings.md#if-your-system-warns-about-a-download)。点击 **连接**。
2. 打开 **所有方式与设置**，然后开启 **整台电脑**。Windows 询问是否允许时，点击 **是**，等待出现 **所有浏览器和应用**。另请参阅[选择哪些内容通过 VPN 连接](whole-computer.zh-CN.md)。
3. 在 Windows 中打开 **设置 → 网络和 Internet → 移动热点**。选择要共享的网络连接，选择 Wi-Fi，记下网络名称和密码，然后开启移动热点。
4. 在 Xbox 上按 Xbox 按钮，打开 **个人资料和系统 → 设置 → 常规 → 网络设置**，然后连接到 Windows 的 Wi-Fi 网络。

某些 Windows 版本会直接共享物理 Wi-Fi 或以太网适配器，而不是 VPN 隧道。请检查 Xbox 商店或应用是否显示 VPN 所在国家/地区。如果 Xbox 仍显示您平时的地址或所在地区，请改用上方适用于 Windows 11 24H2 及更高版本的按钮，或使用下方的网线方法或路由器。

## 用网线连接 Windows 电脑

1. 用网线将 Xbox 连接到 Windows 电脑。在 Proxy Workbench 中保持 **整台电脑** 开启。
2. 在 Windows 中按 Win+R，输入 `ncpa.cpl` 并按 Enter。打开正在使用的 VPN 网络适配器的 **属性**，进入 **共享** 选项卡，勾选允许其他网络用户通过此计算机的 Internet 连接来连接，然后选择连接 Xbox 的以太网适配器。
3. 在 Xbox 上打开 **个人资料和系统 → 设置 → 常规 → 网络设置 → 高级设置**。将 IP 设置和 DNS 设置保持为 **自动**。

## 使用路由器

这是 Xbox 最可靠的连接方式，而且电脑可以关机。您需要[自己的服务器](i-have-a-key.zh-CN.md)。在 Proxy Workbench 中打开 **所有方式与设置 → 连接手机、电视、游戏机或路由器 → 路由器**，然后保存 WireGuard 或 OpenClash 配置文件。另请参阅[电视、游戏机或路由器](tv-console-router.zh-CN.md)和[路由器设置](../phone/other-devices.md#router)。

如果您有一台常开并通过网线连接路由器、且装有 Docker 的 Linux 电脑，也可以使用[家庭 VPN 网关](home-gateway.zh-CN.md)：无需修改路由器，只需将 Xbox 的 IP、网关和 DNS 指向该容器即可。通过 UDP 进行在线游戏和语音聊天时，使用自己的服务器仍比免费服务器更稳定。

## Xbox 云游戏

根据 [Microsoft 的要求](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming)，云游戏至少需要 20 Mbps 下载速度（1080p 最高需 18 Mbps，1440p 最高需 30 Mbps），并通过以太网或 5 GHz Wi-Fi 保持低延迟和低丢包。在电脑上检查[网速和地址](check-connection.zh-CN.md)；在 Android 上打开 **更多 → 游戏和通话** 和 **更多 → 网速和地址**（[Android](phone-android.zh-CN.md)）。免费服务器很少能维持稳定串流，请使用[自己的服务器](i-have-a-key.zh-CN.md)。

## 如何确认连接正常

在 Xbox 的网络设置中运行 **测试网络连接**，然后打开商店或视频应用：如果显示的是 VPN 所在的国家/地区，说明流量正在通过 VPN。

## 哪些流量会经过 VPN，以及如何恢复

- Windows 隧道或路由器转发 Xbox 流量时，商店、视频应用和下载会通过 VPN；在线游戏和 UDP 语音通话最适合在路由器上使用您自己的服务器。
- 使用完毕后，请关闭 Windows 移动热点或 Internet 连接共享，并让 Xbox 重新连接到平时使用的家庭 Wi-Fi。

## 如果设置后没有效果

- <b>Xbox 仍显示您平时的地址。</b>Windows 移动热点绕过了 VPN。请改用网线共享或路由器。
- <b>在线游戏或语音聊天无法使用。</b>这通常与免费服务器上的 UDP 或 NAT 有关。请尝试其他服务器，或在路由器上使用自己的服务器。
- <b>拔掉网线后没有网络。</b>让 Xbox 重新连接到家庭 Wi-Fi，并确认 IP 设置和 DNS 设置为 **自动**。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
