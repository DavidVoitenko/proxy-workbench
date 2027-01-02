---
layout: guide
lang: zh-CN
title: "Apple TV 通过 VPN 连接"
description: "在 Apple TV（tvOS 17 或更新）上安装免费 App Store 应用连接自己的服务器，或无需在 Apple TV 上装应用改用 Linux 家庭网关。"
entrance: open
order: 20.8
---

# Apple TV 通过 VPN 连接

[English](apple-tv.md)

我们的应用无法在 Apple TV 上运行。您主要有两个选择：在 Apple TV（tvOS 17 或更新版本）上安装免费的第三方 VPN 应用，填入自己的服务器或我们的公开列表；或者在通过网线连接的 Linux 电脑上运行我们的[家庭网关](home-gateway.zh-CN.md)，无需在 Apple TV 上安装任何应用。

## 1. 在 Apple TV 上使用免费的 App Store 应用（tvOS 17 或更新）

### 与 iPhone 或 iPad 使用相同的 sing-box 配置

1. 在两台设备上都从 App Store 安装 [sing-box](https://apps.apple.com/app/sing-box-mt/id6785326793)。需要 tvOS 17 或更新版本、iOS 或 iPadOS 15 或更新版本，且两台设备使用相同版本的应用。是否上架取决于您所在的 App Store。
2. 在手机或平板上[添加自动切换配置文件](iphone-auto-switch.zh-CN.md)。您可以扫描电脑上 **手机和其他设备 → iPhone 和 Apple TV** 中的二维码。保存配置文件，并确认已开启自动更新。
3. 将两台设备连接到同一个家庭网络。传输时，sing-box 会要求在两台设备上关闭 VPN。在此期间流量可能会直接连接。如果您需要持续保护，请先推迟传输。保持手机或平板解锁，并打开 sing-box。
4. 在 Apple TV 上的 sing-box 中选择 New Profile → Import from iPhone or iPad → Select Device。选择您的设备，在设备上确认请求，然后在电视上选择该配置文件。如果找不到设备，请检查 sing-box 的本地网络权限，并确认未连接到访客网络。
5. 在 Apple TV 上选中导入的配置文件，开启 VPN，允许 tvOS 提示，然后打开需要的应用。如果刚才暂停了手机或平板上的 VPN，请重新开启。之后电视就可以不依赖手机或电脑直接连接。要断开时，在电视上的 sing-box 中关闭 VPN 即可。

[sing-box 官方页面](https://sing-box.sagernet.org/en/docs/clients/apple/) · [tvOS 导入说明](https://sing-box.sagernet.org/en/docs/clients/apple/features/) · [设备选择界面](https://github.com/SagerNet/sing-box-for-apple/blob/dev/ApplicationLibrary/Views/Profile/ImportProfileView.swift)

### 其他免费应用

自 [tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes) 起，Apple TV HD 和 Apple TV 4K 支持原生 VPN 应用。您也可以试试以下免费应用。是否上架取决于您所在的 App Store。

- **Karing**（[App Store](https://apps.apple.com/app/id6472431552)，开发者 Supernova Nebula LLC，需要 tvOS 17.0 或更新版本）。
- **Happ - Proxy Utility for TV**（[App Store](https://apps.apple.com/app/id6748297274)，开发者 Flyfrog LLC，需要 tvOS 17.6 或更新版本）。

步骤：

1. 在 Apple TV 上打开 App Store，安装 **Karing** 或 **Happ - Proxy Utility for TV**。请核对开发者名称，避免安装到仿冒应用。
2. 准备好[自己服务器](i-have-a-key.zh-CN.md)的链接，或从[服务器页面](https://proxyworkbench.com/servers.zh-CN.html)复制某个国家/地区的列表链接。
3. 按照应用内的导入界面（通过手机或网址）将链接添加到 Apple TV。
4. 启动连接，并允许 tvOS 的 VPN 提示。

公开列表中的免费服务器属于陌生人，他们能看到您打开了哪些网站：不要通过它们登录重要账号或银行（[它安全吗？](is-it-safe.zh-CN.md)）。

## 2. Linux 上的家庭网关（Apple TV 无需装应用）

适用于任何型号的 Apple TV（包括旧款），也无需修改路由器。您需要一台常开并通过网线连接路由器的 Linux 电脑，且已运行 Docker。请先查看[它适合我吗](home-gateway.zh-CN.md#适合我吗)。

1. 启动容器，并运行[全家 VPN](home-gateway.zh-CN.md#设置步骤) 中的 `steps` 命令。
2. 在 Apple TV 上打开 **设置 → 网络**，选择 **Wi-Fi** 或 **以太网** 连接。
3. 打开 **配置 IP**，选择 **手动**，填入 `steps` 显示的设备 IP 地址、子网掩码和路由器（容器地址）。
4. 打开 **配置 DNS**，选择 **手动**，填入容器地址。
5. 在路由器设置中关闭 IPv6，避免流量绕过仅支持 IPv4 的网关（[检查 IPv6](home-gateway.zh-CN.md#检查-ipv6)）。

要让 Apple TV 恢复正常上网，请将 **配置 IP** 和 **配置 DNS** 改回 **自动**。

## 其他方式

- **AirPlay 全屏镜像：** 在 Mac、iPhone 或 iPad 上开启 VPN，然后将整个屏幕镜像到 Apple TV（[Apple AirPlay](https://support.apple.com/en-us/102661)）。视频播放器里的 AirPlay 按钮会绕过 VPN，因为是由 Apple TV 自己加载视频。
- **HDMI 线或路由器：** 用 HDMI 线连接电脑，或设置带[自己服务器的路由器](tv-console-router.zh-CN.md#适合有经验的用户路由器)。

面向普通用户的 Apple TV 型号在 Wi-Fi 设置下没有手动代理菜单；tvOS 上的手动代理需要通过 MDM 配置描述文件下发。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
