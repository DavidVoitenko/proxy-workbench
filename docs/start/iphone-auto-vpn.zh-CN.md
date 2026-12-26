---
layout: guide
lang: zh-CN
title: "iPhone 自动开启 VPN：陌生 Wi-Fi 和指定应用"
description: "如何使用快捷指令、按需连接在 iPhone 上自动开启 VPN，以及配置描述文件生成器支持的功能。"
entrance: open
order: 14.1
---

# iPhone 自动开启 VPN：陌生 Wi-Fi 和指定应用

[English](iphone-auto-vpn.md)

即使没有电脑，iPhone 也可以通过 Apple 的 **快捷指令** 应用（[Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)）和 [Karing](https://apps.apple.com/app/id6472431552)，在您打开指定应用或离开家庭 Wi-Fi 时自动开启 VPN。如果想让 VPN 保持连接，请使用 iOS 的 **按需连接**（[Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)）。

## 打开指定应用时

Hiddify 没有可在应用外启动隧道的快捷指令操作，因此请使用 **Karing**。先在 Karing 内手动连接一次，让 iOS 保存 VPN 配置。

1. 打开 **快捷指令**，切换到 **自动化** 标签页。
2. 点按 **+**，选择 **App**。
3. 选择需要的应用，保持勾选 **已打开**，选择 **立即运行**，然后点按 **下一步**。
4. 点按 **新建空白自动化**，搜索 **Karing**，添加其 VPN 开关操作，并将 **ON** 设为开启。
5. 点按 **完成**。如果想在关闭该应用时关闭 VPN，再创建一条自动化：选择 **已关闭**，并将开关设为关闭。

在部分 iOS 版本上，Karing 的快捷指令开关可能无法正确更新状态：如果遇到这种情况，请直接在 Karing 内点按盾牌图标。

## 连接到陌生 Wi-Fi 时

快捷指令只能按指定网络触发，不能直接匹配任意未知 Wi-Fi，因此请以家庭网络为触发条件：

1. 在 **快捷指令** 中打开 **自动化 → + → 无线局域网**（[Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)）。
2. 选择您的家庭网络，勾选断开连接时触发，选择 **立即运行**，并添加用于开启 VPN 的 **Karing** 操作。
3. 再创建一条自动化，在加入家庭网络时关闭 **Karing**。

如果想让 VPN 始终保持连接，请打开 **设置 → VPN**，点按 **Karing** 旁边的“i”，开启 **按需连接**（或在 Karing 内开启 **Always keep connected**）。

如果 VPN 总是自动开启而您想停用它，请查看[如何关闭或移除任意 VPN](turn-off-vpn.zh-CN.md)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
