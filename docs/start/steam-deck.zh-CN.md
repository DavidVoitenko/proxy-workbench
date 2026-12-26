---
layout: guide
lang: zh-CN
title: "Steam Deck：首次更新与游戏模式下的 VPN"
description: "通过带 VPN 的网络更新新 Steam Deck，并在不修改 SteamOS 的前提下于游戏模式保持 WireGuard VPN 开启。"
entrance: open
order: 19.5
---

# Steam Deck：首次更新与游戏模式下的 VPN

[English](steam-deck.md)

新的 Steam Deck 在受限网络中无法下载首次更新，或者切回游戏模式后 VPN 就断开了。

## 首次启动与更新

初始设置界面没有代理设置栏，而普通的 Android 热点不会走 VPN。请把 Steam Deck 连接到已经带有 VPN 的网络：

- [安装了您自己服务器的路由器](home-router.zh-CN.md)，或[基于 Linux 的家庭网关](home-gateway.zh-CN.md)。
- 运行 Proxy Workbench 并开启 **整台电脑**、且已为热点设置网络共享的 Windows 电脑（见 [Xbox](xbox.zh-CN.md)）。

根据 [Valve 指南](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28)，LCD 机型出厂处于电池存储模式：开机前请先短暂接通电源。

## 游戏模式下的 VPN

在桌面模式中添加 WireGuard 配置文件后，它会保存在 NetworkManager 中，不会改动只读的 SteamOS 系统文件（[Steam Deck 桌面模式常见问题](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)）：

1. 按下 STEAM → Power → Switch to Desktop（右侧触控板移动鼠标，STEAM + X 打开键盘）。
2. 为[自己的服务器](i-have-a-key.zh-CN.md)保存 WireGuard `.conf` 文件，并复制到 Steam Deck 上。
3. 打开 System Settings → Connections（或 Network）→ + → Import VPN connection，选择该 `.conf` 文件并保存。
4. 在新建的 VPN 连接上点击 Connect，然后在浏览器里确认网页能否打开。
5. 双击桌面上的 Return to Gaming Mode。切换模式后，检查 VPN 是否仍保持连接。不要默认它在睡眠或重启后仍有效。要关闭它，请返回桌面模式并断开连接。

如果没有自己的服务器，也可以在桌面模式的网络设置中手动填写 HTTP/HTTPS 代理，使用 [Android 共享 VPN](share-from-phone.zh-CN.md) 或电脑上显示的 **地址** 和 **端口**。只有支持代理的应用才会把 TCP 流量送过去；使用 UDP 的联机游戏可能会暴露您的真实地址。

## 如果还是不行

- 睡眠或更新后 VPN 消失了。请切回桌面模式，重新连接保存的 WireGuard 配置文件。不要通过 `pacman` 安装 VPN 工具，因为 SteamOS 更新会清除系统级改动。
- 停止共享后没有网络。请在桌面模式的网络设置中关闭手动代理。
- 首次更新卡住。请尝试用有线网卡连接带 VPN 的路由器，或换一台更近的服务器。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
