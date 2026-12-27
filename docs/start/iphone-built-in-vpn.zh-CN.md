---
layout: guide
lang: zh-CN
title: "iPhone 内置 VPN：能做什么，不能做什么"
description: "为什么 iPhone 设置支持您自己的 IKEv2 服务器，但不支持 VLESS、WireGuard 或公开服务器列表。"
entrance: open
order: 14.9
---

# iPhone 内置 VPN：能做什么，不能做什么

[English](iphone-built-in-vpn.md)

您想只用 Apple 自带的 **设置 → VPN** 或 `.mobileconfig` 描述文件在 iPhone 上开启 VPN，不从 App Store 安装任何应用。

## VPN Gate

服务器由陌生人运营，他们可以看到并记录你访问的网站地址。L2TP/IPsec 使用较旧的加密方式和公开的共享密钥。

[无需安装应用或使用 App Store](https://proxyworkbench.com/iphone.zh-CN.html#builtin) · 查看上次检查结果

先查看检查日期。列表不会自动更新。用 Safari 下载描述文件，打开后轻点“允许”。在“设置”中打开“已下载描述文件”。此文件未经签名。安装前请确认其中只有 VPN Gate 连接，没有证书或设备管理设置。

在“通用 → VPN 与设备管理 → VPN”中选择服务器并开启 VPN。连接中断后，流量可能不再经过 VPN。请手动选择其他服务器。若要删除全部连接，请打开“Proxy Workbench · VPN Gate”，轻点“移除描述文件”。

在 [VPN Gate](https://www.vpngate.net/en/) 选择一台 L2TP/IPsec 服务器，阅读运营者的使用条款。在 VPN 列表中添加 L2TP 配置，输入服务器地址和[登录信息](https://www.vpngate.net/en/howto_l2tp.aspx)。选择是否通过 VPN 发送所有流量，然后保存。

## IKEv2

[为 Apple 设备搭建自己的 IKEv2 服务器](iphone-own-server.zh-CN.md)

**手机和其他设备 → iPhone 和 Apple TV → 内置 VPN**

如果您有自己的服务器，推荐使用内置 VPN。设置完成后无需使用这台电脑。请仅使用自己服务器提供的描述文件，并在安装前核对地址和证书。 请选择不超过 256 KB 的 XML 格式 IKEv2 描述文件。

**显示二维码** · 仅限家庭网络，5 分钟内可下载一次. 请勿向他人展示此码。在同一网络中用 Safari 打开。如果出现警告，请核对地址和证书指纹。允许下载后，在 8 分钟内打开“设置”→“已下载描述文件”→“安装”。

**取消下载** · [sing-box](iphone-auto-switch.zh-CN.md)

- **它能做什么：** 连接**您自己的 IKEv2 服务器**（例如 strongSwan），可以手动填写或通过 `.mobileconfig` 描述文件导入，支持现代加密（例如 AES-256-GCM 和 SHA2-256）、用户名和密码（EAP）、证书或共享密钥、MOBIKE 以及按需连接规则。iPhone 也支持导入加密 DNS 的 `.mobileconfig` 描述文件（`proxy-workbench unblock share --dns`），但仅靠 DNS 并不是 VPN。
- **它不能做什么：** Apple 的内置客户端不支持 `VLESS`、`VMess`、`Trojan`、`Shadowsocks`、`Hysteria 2`、`TUIC` 或 `WireGuard`。

1. 如果您已经有自己的 IKEv2 服务器，请打开 **设置 → 通用 → VPN 与设备管理 → VPN → 添加 VPN 配置**，选择 **IKEv2**，填写服务器、远程 ID、本地 ID 以及登录信息或证书，然后开启。
2. 如果您的 IKEv2 服务器提供 `.mobileconfig` 文件，请用 **Safari** 打开（其他浏览器只会保存文件），点按 **允许**，并在 8 分钟内打开 **设置 → 已下载描述文件 → 安装**（[Apple](https://support.apple.com/102400)）。
3. 如果想在没有电脑的情况下，在 iPhone 上使用我们的公开服务器列表，或者 VLESS、Trojan、Shadowsocks、WireGuard 密钥，请改从 App Store 安装一个免费应用：请参阅[您的 iPhone：一个适合您的方法](iphone.zh-CN.md)和[iPhone 免费服务器：Happ、Streisand、Karing、Hiddify、V2Box](iphone-apps.zh-CN.md)。
4. 如果无法安装应用，且同一 Wi-Fi 下有一台电脑，请使用一行式 Wi-Fi 代理或加密 DNS 描述文件：请参阅[单个文件的加密 DNS 和一行式 Wi-Fi 代理](iphone-dns-proxy.zh-CN.md)。

## 如果还是不行

- **内置 IKEv2 一直停在“正在连接”或经常断开。** 网络可能屏蔽了 IKEv2（UDP 500/4500），或者服务器使用了新版 iOS 已不再支持的旧加密算法。请改在 [Hiddify 或 Karing](iphone.zh-CN.md) 中使用带伪装的协议。
- **下载的 `.mobileconfig` 消失了。** 请在 8 分钟内前往 **设置 → 已下载描述文件** 安装。旧描述文件可在 **设置 → 通用 → VPN 与设备管理** 中移除。
- **不确定哪种方法适合您的 iPhone。** 回答三个简短问题：[您的 iPhone：一个适合您的方法](iphone.zh-CN.md)。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
