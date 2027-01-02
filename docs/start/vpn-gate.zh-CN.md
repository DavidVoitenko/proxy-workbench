---
layout: guide
lang: zh-CN
title: "VPN Gate 和免费公共服务器"
description: "Proxy Workbench 不包含 VPN Gate 中继节点，了解如何改用我们自己的免费服务器列表。"
entrance: open
order: 42
---

# VPN Gate 和免费公共服务器

[English](vpn-gate.md)

您在寻找类似 [VPN Gate](https://www.vpngate.net/)（筑波大学项目）的免费志愿者服务器，或尝试在 Proxy Workbench 中打开 VPN Gate 的 `.ovpn` 文件。

Proxy Workbench **不包含** VPN Gate 服务器，也无法打开 `.ovpn`、SoftEther、L2TP/IPsec 或 MS-SSTP 配置文件。相反，它使用的是自己的免费公共服务器列表（VLESS、VMess、Shadowsocks、Trojan、Hysteria2 等），每 3 小时在[实时服务器页面](https://proxyworkbench.com/servers.zh-CN.html)更新一次。

1. 打开 Proxy Workbench，进入 **互联网**，然后点击 **连接**。点击一次 **明白，连接** 以允许使用免费服务器。
2. 需要日本或其他国家？在电脑或 Android 上点击 **国家**，输入国家名称或 `JP` 并选中（[选择国家或地区](choose-country.zh-CN.md)）。
3. 要查看哪些国家当前有响应，请打开[服务器页面](https://proxyworkbench.com/servers.zh-CN.html)。
4. 如果您确实需要 VPN Gate 的 SoftEther、OpenVPN 或 L2TP/IPsec 中继节点，请直接从 [vpngate.net](https://www.vpngate.net/) 下载，并使用支持这些协议的客户端。

VPN Gate 志愿者中继节点和我们的免费公共服务器都由陌生人运营，对方可以看到您打开了哪些网站。切勿通过它们输入密码或使用网银（[使用 VPN 安全吗？](is-it-safe.zh-CN.md)）。

## 如果还是不行

- **`.ovpn` 文件被拒绝。** Proxy Workbench 不支持 OpenVPN 或 SoftEther。请使用内置的免费服务器，或在 VPN Gate 推荐的客户端中打开其配置。
- **想要的国家没有可用服务器。** 点击 **搜索更多**（Android 上为 **继续查找**），或选择附近目前有响应的国家。
- **每天都需要稳定的服务器。** 免费公共服务器会不时上下线，建议考虑[设置自己的服务器](own-server.zh-CN.md)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
