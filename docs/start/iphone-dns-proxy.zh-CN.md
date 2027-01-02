---
layout: guide
lang: zh-CN
title: "单个文件的加密 DNS 和一行式 Wi-Fi 代理"
description: "Proxy Workbench 为无需安装应用的 iPhone 提供的现有功能：加密 DNS 描述文件和一行式自动 Wi-Fi 代理。"
entrance: open
order: 14.6
---

# 单个文件的加密 DNS 和一行式 Wi-Fi 代理

[English](iphone-dns-proxy.md)

这两个选项在 Proxy Workbench 中都已提供，都需要借助同一 Wi-Fi 下的电脑使用：加密 DNS 描述文件通过终端提供，一行式 Wi-Fi 代理则直接内置在桌面应用中。离开家庭 Wi-Fi 后，两者都无法替代完整的 VPN。

## 单个文件的加密 DNS（iOS 14 及更高版本）

`.mobileconfig` 描述文件会通过 Cloudflare（`cloudflare`）、Google（`google`）、Quad9（`quad9`）或 AdGuard（`adguard`）加密 DNS 查询。它不是 VPN：它只能针对简单的屏蔽隐藏 DNS 查询，不会更改您的 IP 地址（[代理、VPN、Tor 和 DNS](vpn-proxy-tor-dns.zh-CN.md)）。

1. 在电脑的终端中运行：

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   您可以将 `cloudflare` 替换为 `google`、`quad9` 或 `adguard`。
2. 在同一 Wi-Fi 下用 iPhone 相机扫描二维码，并在 **Safari** 中打开页面（其他浏览器无法安装描述文件）。出现关于电脑证书的警告是正常的：仅在地址匹配时继续。
3. 轻点 **下载设置** 并轻点 **允许**。
4. 在 8 分钟内，打开 **设置 → 已下载描述文件** 并轻点 **安装**（[Apple](https://support.apple.com/102400)）。

以后如需移除该描述文件，请打开 **设置 → 通用 → VPN 与设备管理** 并轻点 **移除描述文件**（[Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)）。目前桌面端还没有按钮，网站上也没有直接下载 `.mobileconfig` 的入口：暂时只能在终端中使用。更多详情：[从电脑连接手机](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone)。

## Wi-Fi 中的一行式代理

这种方式无需在 iPhone 上安装任何应用，即可让 Safari 和大多数 iPhone 应用通过电脑上的 Proxy Workbench 连接（[Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)）。

1. 在电脑上打开 **互联网**，点击 **连接**，等待显示 **您已连接**。
2. 点击 **所有方式与设置 → 连接手机、电视、游戏机或路由器 → iPhone → 无需应用，通过此 Wi-Fi**。（终端命令：`proxy-workbench unblock share --wifi`。）
3. 在 iPhone 上扫描二维码，轻点 **复制地址**。
4. 打开 **设置 → 无线局域网**，轻点当前网络旁边的“i”，在最下方打开 **配置代理**，选择 **自动**，将地址粘贴到 **URL** 中，然后轻点 **存储**。
5. 返回手机页面并轻点 **检查**。

**限制：** 只有当电脑保持开机并连接在同一 Wi-Fi 下时才有效（附近没有电脑时，无法使用远程的一行式代理）。通话、游戏、邮件和部分聊天应用不经过电脑。使用完毕后，请将 **配置代理** 改回 **关闭**，否则电脑关机后网站会打不开或一直加载。更多详情：[连接 iPhone：三种方法](phone-iphone.zh-CN.md#2-不用应用通过当前-wi-fi)。

如果电脑使用的是免费服务器，这些服务器由陌生人运营，他们能看到您访问了哪些网站。请不要通过它们输入密码或打开银行网站。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目团队。
