---
layout: guide
lang: zh-CN
title: "较旧的 iPhone：您的 iOS 版本可以安装哪款免费应用"
description: "按 iOS 版本整理的 App Store 免费应用表格，以及运行 iOS 12、13 或 14 的 iPhone 该怎么办。"
entrance: open
order: 14.2
---

# 较旧的 iPhone：您的 iOS 版本可以安装哪款免费应用

[English](iphone-old.md)

请在 **设置 → 通用 → 关于本机** 中查看您的 iOS 版本（[Apple](https://support.apple.com/109065)）。在 iOS 15 及更高版本上，五款主要的 App Store 免费应用都可以直接安装。在 iOS 12–14 上，请使用 [Fair VPN](https://apps.apple.com/app/id1533873488)、[OneClick](https://apps.apple.com/app/id1545555197)，或通过家庭 Wi-Fi 下的电脑连接，无需在 iPhone 上安装应用。

| iOS 版本 | 免费应用（开发者） | 备注 |
| --- | --- | --- |
| iOS 15.5 或更高版本 | [Hiddify Proxy & VPN](https://apps.apple.com/app/id6596777532) (Holistic Resilience) 以及所有 iOS 15.0 应用 | [服务器页面](https://proxyworkbench.com/servers.zh-CN.html)提供一键 **Hiddify** 按钮 |
| iOS 15.0 或更高版本 | [Karing](https://apps.apple.com/app/id6472431552) (SUPERNOVA NEBULA LLC)、[Happ - Proxy Utility](https://apps.apple.com/app/id6504287215) (Flyfrog LLC)、[Streisand](https://apps.apple.com/app/id6450534064) (ARCADIA ODYSSEY INC.)、[V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) (techlaim) | 从[服务器页面](https://proxyworkbench.com/servers.zh-CN.html)粘贴订阅链接；查看[五款免费应用对比表](iphone-apps.zh-CN.md) |
| iOS 14.0–14.8 | [OneClick](https://apps.apple.com/app/id1545555197) (WE MUM PTY LTD)、[Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | OneClick 支持 Shadowsocks、Trojan 和 VMess；我们的[加密 DNS 描述文件](iphone-dns-proxy.zh-CN.md)也适用（[Apple](https://support.apple.com/102400)） |
| iOS 13.0–13.7 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.)、[1.1.1.1](https://apps.apple.com/app/id1423538627) (Cloudflare Inc.) | 1.1.1.1 提供加密 DNS 和 WARP，但限制较严格的网络可能会屏蔽它 |
| iOS 12.0–12.5 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | 支持 VLESS、VMess、Trojan 和 Shadowsocks |

最低 iOS 版本要求和是否免费均已通过 App Store（`itunes.apple.com/lookup`）核对。

## 在 iOS 12–14 上该怎么办

1. 安装 [Fair VPN](https://apps.apple.com/app/id1533873488)（iOS 12+）或 [OneClick](https://apps.apple.com/app/id1545555197)（iOS 14+）。应用是否上架取决于您的 Apple 账号所在的国家或地区。
2. 打开[服务器页面](https://proxyworkbench.com/servers.zh-CN.html)，复制任意其他国家或地区的链接，或粘贴您自己的服务器密钥。较旧的应用可能会跳过较新的协议（如 REALITY 或 Hysteria2），因此建议优先选择普通的 VLESS、VMess、Trojan 或 Shadowsocks 服务器，或使用您自己的服务器。
3. 如果 iPhone 上无法安装任何应用，请通过电脑使用 **无需应用，通过此 Wi-Fi**（[指南](phone-iphone.zh-CN.md#2-不用应用通过当前-wi-fi)），或使用 Linux [家庭网关](home-gateway.zh-CN.md)。这两种方式适用于任何支持 Wi-Fi 的 iOS 版本。

这些应用由其他人开发，本项目无法控制它们。请在 App Store 中核对开发者名称，避免安装付费的仿冒应用。

免费服务器由陌生人运营，他们能看到您访问了哪些网站。请不要通过它们输入密码或打开银行网站。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目团队。
