---
layout: guide
lang: zh-CN
title: "如何关闭或移除任意 VPN"
description: "在 iPhone、Android、Windows 或 Mac 上关闭或删除 VPN，以及断网时如何恢复上网。"
entrance: both
order: 6
---

# 如何关闭或移除任意 VPN

[English](turn-off-vpn.md)

关闭 VPN 后，它仍保留在设备上；移除 VPN 则会将其删除。无论哪种方式，付费套餐都会继续计费，请查看[如何取消订阅](cancel-vpn-subscription.zh-CN.md)。如果设备来自公司或学校，请先询问负责管理的人员。

## iPhone 和 iPad

1. 打开 **设置 → 通用 → VPN 与设备管理**。
2. 如要关闭 VPN，在这里断开连接即可。
3. 如要移除，点按它旁边的“i”，然后点按 **删除 VPN** 并确认（[Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)）。
4. 同时删除 VPN 的应用：长按其图标，选择 **移除 App** 并删除（[Apple](https://support.apple.com/en-us/101550)）。

## iPhone 上的 VPN 自动开启

- **按需连接。** 点按 VPN 旁边的“i”。如果看到 **按需连接**，请将其关闭。
- **应用。** 某些 VPN 应用可能会重新添加 VPN。请在应用内关闭自动连接，或直接删除该应用。
- **描述文件。** 在 **设置 → 通用 → VPN 与设备管理** 中，点按不需要的描述文件，再点按 **移除描述文件**，然后重启 iPhone。随描述文件安装的设置和应用也会一并移除（[Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)）。

## Android

1. 打开 **设置 → 网络和互联网 → VPN**。不同手机上的名称可能略有不同：如果找不到，请在设置中搜索“VPN”。
2. 点按 VPN 旁边的齿轮图标，关闭该 VPN。如果开启了 **始终开启的 VPN**，也请将其关闭。
3. 如要移除，点按 **取消保存**（[Google](https://support.google.com/android/answer/9089766)）。
4. 如果它是随应用安装的，请打开 **Google Play**，点按您的头像，依次选择 **管理应用和设备**、**管理**，找到该应用并点按 **卸载**（[Google](https://support.google.com/googleplay/answer/13627402)）。

## Windows

1. 如要关闭，点击任务栏上的网络图标，将 VPN 关闭。相同的 VPN 选项也位于 **设置 → 网络和 Internet → VPN**（[Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)）。
2. 如果是带有独立程序的 VPN，请打开 **设置 → 应用 → 已安装的应用**，找到它，点击三个点并选择 **卸载**（[Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)）。
3. 手动添加到 Windows 的连接可以在 PowerShell 中移除：`Get-VpnConnection` 用于查看名称，`Remove-VpnConnection -Name "名称"` 用于删除指定连接（[Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)）。

## Mac

1. 打开 **系统设置**，在左侧点击 **VPN**，然后关闭开关。
2. 如要移除，点击它旁边的“i”，再点击 **移除配置**（[Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)）。同一页面中还有 **按需连接**：如果 VPN 会自动重新开启，请将其关闭。
3. 描述文件：打开 **系统设置 → 通用 → 设备管理**，选择并移除（[Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)）。
4. 应用：如果带有卸载程序，请运行卸载程序；否则将其从 **应用程序** 拖到废纸篓（[Apple](https://support.apple.com/en-us/102610)）。

## 使用 VPN 后无法上网

VPN 可能会留下代理或 DNS 设置。请先重启电脑，再检查以下位置。在公司电脑上，这些设置可能是特意设置的。

- **Windows，代理。** 打开 **设置 → 网络和 Internet → 代理**：在 **使用代理服务器** 旁边点击 **设置**，将其关闭并点击 **保存**。对 **使用设置脚本** 执行相同操作（[Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)）。
- **Windows，DNS。** 打开 **设置 → 网络和 Internet → WLAN** 或 **以太网**，进入当前网络，在 **IP 分配** 旁边点击 **编辑**，选择 **自动 (DHCP)** 并点击 **保存**（[Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)）。修改前请先记下原来的数值。
- **Mac，代理。** 打开 **系统设置 → 网络**，进入当前连接，点击 **详细信息 → 代理**：关闭不是您自己设置的代理，然后点击 **好**。
- **Mac，DNS。** 在同一个 **详细信息** 中选择 **DNS**：选中不是您添加的服务器，点击减号按钮（[Apple](https://support.apple.com/guide/mac-help/mh14127/mac)）。

## 如果该 VPN 是 Proxy Workbench

- **断开连接** 会恢复应用修改过的网络设置。
- 如果程序崩溃，请重新启动应用。如果提示设置尚未恢复，点击 **详细信息**，再点击 **恢复设置**。
- 如果您为整台电脑开启了加密 DNS，请点击 **恢复原来的设置**。
- 如要彻底卸载，请按照[卸载应用](remove-the-app.zh-CN.md)的步骤操作。

应用只会撤销它自己所做的更改。其他 VPN 留下的设置，请按上面的说明手动移除。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
