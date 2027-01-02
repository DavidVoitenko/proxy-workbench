---
layout: guide
lang: zh-CN
title: "Samsung 和 LG 电视通过 VPN 连接"
description: "我们的 VPN 应用无法安装在 Tizen 或 webOS 上。请使用家庭网关，或借助电视旁的电脑或手机。"
entrance: open
order: 20.3
---

# Samsung 和 LG 电视通过 VPN 连接

[English](tv-samsung-lg.md)

Samsung 电视运行 Tizen，LG 电视运行 webOS。我们的应用无法安装在它们上面。它们的网络设置允许填写 IP 地址、子网掩码、网关和 DNS（[Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/)、[LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)），但没有 HTTP 代理菜单，因此无法填入我们程序提供的地址和端口。

## 通过家庭网关

**需要准备：** 一台常开并通过网线连接路由器的 Linux 电脑。请先[设置家庭网关](home-gateway.zh-CN.md)，它会显示要填入电视的四组数值。

1. Samsung：打开 **设置 → 常规（或 连接）→ 网络 → 网络状态 → IP 设置**。将 **IP 设置** 和 **DNS 设置** 改为 **手动输入**。
2. webOS 6 或更新版本的 LG：打开 **所有设置 → 常规 → 网络**，选择有线或 Wi-Fi 连接，再选择 **编辑**（Wi-Fi 下为 **高级 Wi-Fi 设置**），关闭 **自动设置**。旧型号请从 **所有设置 → 网络** 或 **连接** 开始。
3. 填入网关显示的 IP 地址、子网掩码、网关和 DNS，然后连接。
4. 如要恢复，把所有选项改回自动即可。

同时请在路由器中[检查 IPv6](home-gateway.zh-CN.md#检查-ipv6)，否则部分流量会绕过 VPN。

<a id="through-a-windows-computer"></a>

## 通过 Windows 电脑

让电视连接到电脑开启的 Wi-Fi。

1. 在 Proxy Workbench 中选择 **互联网**，点击 **连接**，打开 **所有方式与设置** 并开启 **整台电脑**。Windows 弹出提示时点击 **是**。
2. 在 Windows 中打开 **设置 → 网络和 Internet → 移动热点** 并将其开启。
3. 在电视上连接到该 Wi-Fi 网络。

部分 Windows 版本会绕过 VPN 直接共享普通网络。如果电视仍显示您原来的国家/地区，请改用家庭网关或[电脑网线](xbox.zh-CN.md#用网线连接-windows-电脑)。

## 投屏电脑或手机画面

这样视频会在您的设备上通过 VPN 播放，电视只负责显示画面。

- 从电脑接 HDMI 线是最简单的方式。
- 不用线缆：Windows 上按 [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display)，Mac 上使用[屏幕镜像](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac)，手机上使用 [Samsung 投屏](https://www.samsung.com/us/support/answer/ANS10001896/) 或 [LG 投屏](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809)。并非所有型号都支持上述全部方式。
- 请镜像整个屏幕。视频播放器里的投屏按钮会让电视绕过 VPN 自行加载视频。
- Samsung 建议，如果镜像提示 VPN 设置错误，请关闭 VPN；这种情况下请改用连接线。部分付费服务不允许镜像。

用手机热点不行：我们的手机应用通过地址和端口共享 VPN，而这些电视没有地方填写这些信息。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
