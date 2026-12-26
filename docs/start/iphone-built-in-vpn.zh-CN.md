---
layout: guide
lang: zh-CN
title: "iPhone 内置 VPN：能做什么，不能做什么"
description: "为什么 iPhone 设置支持您自己的 IKEv2 服务器，但不支持 VLESS、WireGuard 或公开服务器列表。"
entrance: open
order: 14.8
---

# iPhone 内置 VPN：能做什么，不能做什么

[English](iphone-built-in-vpn.md)

您想只用 Apple 自带的 **设置 → VPN** 或 `.mobileconfig` 描述文件在 iPhone 上开启 VPN，不从 App Store 安装任何应用。

- **它能做什么：** 连接**您自己的 IKEv2 服务器**（例如 strongSwan），可以手动填写或通过 `.mobileconfig` 描述文件导入，支持现代加密（例如 AES-256-GCM 和 SHA2-256）、用户名和密码（EAP）、证书或共享密钥、MOBIKE 以及按需连接规则。iPhone 也支持导入加密 DNS 的 `.mobileconfig` 描述文件（`proxy-workbench unblock share --dns`），但仅靠 DNS 并不是 VPN。
- **它不能做什么：** Apple 的内置客户端不支持 `VLESS`、`VMess`、`Trojan`、`Shadowsocks`、`Hysteria 2`、`TUIC` 或 `WireGuard`。公开服务器列表无法通过内置 VPN 设置连接。Proxy Workbench 的自建服务器安装的是 Mihomo 而不是 IKEv2，因此应用不会生成现成的 `.mobileconfig` VPN 描述文件。IKEv2 也没有流量伪装，在过滤 VPN 协议的网络中很容易被屏蔽。

1. 如果您已经有自己的 IKEv2 服务器，请打开 **设置 → 通用 → VPN 与设备管理 → VPN → 添加 VPN 配置**，选择 **IKEv2**，填写服务器、远程 ID、本地 ID 以及登录信息或证书，然后开启。
2. 如果您的 IKEv2 服务器提供 `.mobileconfig` 文件，请用 **Safari** 打开（其他浏览器只会保存文件），点按 **允许**，并在 8 分钟内打开 **设置 → 已下载描述文件 → 安装**（[Apple](https://support.apple.com/102400)）。
3. 如果想在没有电脑的情况下，在 iPhone 上使用我们的公开服务器列表，或者 VLESS、Trojan、Shadowsocks、WireGuard 密钥，请改从 App Store 安装一个免费应用：请参阅[您的 iPhone：一个适合您的方法](iphone.zh-CN.md)和[iPhone 免费服务器：Happ、Streisand、Karing、Hiddify、V2Box](iphone-apps.zh-CN.md)。
4. 如果无法安装应用，且同一 Wi-Fi 下有一台电脑，请使用一行式 Wi-Fi 代理或加密 DNS 描述文件：请参阅[单个文件的加密 DNS 和一行式 Wi-Fi 代理](iphone-dns-proxy.zh-CN.md)。

## 如果还是不行

- **内置 IKEv2 一直停在“正在连接”或经常断开。** 网络可能屏蔽了 IKEv2（UDP 500/4500），或者服务器使用了新版 iOS 已不再支持的旧加密算法。请改在 [Hiddify 或 Karing](iphone.zh-CN.md) 中使用带伪装的协议。
- **下载的 `.mobileconfig` 消失了。** 请在 8 分钟内前往 **设置 → 已下载描述文件** 安装。旧描述文件可在 **设置 → 通用 → VPN 与设备管理** 中移除。
- **不确定哪种方法适合您的 iPhone。** 回答三个简短问题：[您的 iPhone：一个适合您的方法](iphone.zh-CN.md)。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
