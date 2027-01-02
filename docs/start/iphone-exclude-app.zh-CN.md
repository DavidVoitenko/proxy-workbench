---
layout: guide
lang: zh-CN
title: "在 iPhone 上为单个应用关闭 VPN"
description: "为什么 iOS 通常不允许从 VPN 中排除单个应用，以及在 iPhone 上有哪些实用的替代方法。"
entrance: open
order: 14.4
---

# 在 iPhone 上为单个应用关闭 VPN

[English](iphone-exclude-app.md)

iOS 通常不允许普通 VPN 应用按名称排除另一个应用。Apple 只允许由企业或机构通过 MDM 管理的设备使用单应用 VPN（Per-App VPN）规则（[Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)）。因此，[Hiddify](https://apps.apple.com/app/id6596777532) 和 [Karing](https://apps.apple.com/app/id6472431552) 都没有像 Android 那样的应用排除列表。

## 替代方法

### 1. 按网站名称（域名）设置规则

如果某个服务拒绝通过 VPN 访问，请将其域名（例如银行网站域名）添加到 [Karing](https://apps.apple.com/app/id6472431552) 或 [Streisand](https://apps.apple.com/app/id6450534064) 的直连路由规则中。这样访问该域名时会直接连接，其他流量仍走 VPN。

### 2. 打开该应用时自动关闭 VPN

使用 Apple 的 **快捷指令** 应用（[Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)）和 **Karing** 创建两条自动化：

1. **自动化 → + → App**：选择该应用，勾选 **已打开**，选择 **立即运行**，然后添加用于关闭 VPN 的 **Karing** 操作。
2. 再创建一条自动化，在 **已关闭** 时重新开启 **Karing**。

完整步骤见[iPhone 自动开启 VPN](iphone-auto-vpn.zh-CN.md)。请注意，该应用打开期间，iPhone 的所有流量都会直接连接，不经过 VPN。

### 3. 应用内的地区规则

设置时选择您目前所在的国家或地区：在 [Hiddify](https://apps.apple.com/app/id6596777532) 中是 **地区**（Region），在 [Karing](https://apps.apple.com/app/id6472431552) 中是 **国家与地区**（Country Or Region）。这样会自动让许多本地网站直接连接，无需自己维护列表。

### 4. 通过家里的电脑

当 iPhone 通过 Proxy Workbench 的 **无需应用，通过此 Wi-Fi**（[指南](phone-iphone.zh-CN.md#2-不用应用通过当前-wi-fi)）连接时，在电脑上打开 **所有方式与设置 → 选择哪些网站走连接 → 除以下网站外的全部**，添加域名并点击 **保存**。

在 Android 和桌面电脑上，可以直接按名称排除单个应用（[只让一个程序通过 VPN](one-program.zh-CN.md)）。

## 请注意

任何直接连接的网站或应用都会看到您的真实 IP 地址，您的网络服务商也能看到您在访问它。对于银行、密码和支付，直接连接通常比使用陌生人运营的免费服务器更安全。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目团队。
