---
layout: guide
lang: zh-CN
title: "从其他 VPN 应用迁移过来"
description: "将兼容的服务器链接、订阅和网站例外导入 Proxy Workbench。"
entrance: both
order: 4.5
---

# 从其他 VPN 应用迁移过来

[English](move-from-another-app.md)

您打算从其他 VPN 或代理应用切换到 Proxy Workbench，希望把服务器和网站列表带过来，同时不断网。

**支持迁移的内容：** 链接（`vless://`、`vmess://`、含 Outline 的 `ss://`、`trojan://`、`hysteria2://`、`tuic://`、`anytls://`、`wireguard://`、AmneziaVPN 的 `vpn://`）、`https://` 订阅、Clash/Mihomo YAML、sing-box JSON、Xray/V2Ray JSON、SIP008 JSON、WireGuard/AmneziaWG `.conf`、Base64 列表和 `.pwopen`。

**不支持迁移的内容：** OpenVPN（`.ovpn`）、IKEv2、SoftEther，以及只能用邮箱和密码登录的封闭式付费 VPN 应用。如果服务商的账号后台提供 WireGuard `.conf` 文件，可以改用该文件导入。

1. 在旧应用（如 Hiddify、v2rayN、Nekobox、Clash、Outline、WireGuard 或 AmneziaVPN）中复制服务器链接或订阅地址，或者导出配置文件。请保管好密钥，不要外泄。
2. 断开并关闭旧 VPN 应用，以免两个应用互相冲突（[如何关闭或移除任意 VPN](turn-off-vpn.zh-CN.md)）。
3. 打开 Proxy Workbench，进入 **互联网**，点击 **我有自己的代理**。
4. 粘贴链接或 `https://` 订阅，或者点击 **还有哪些可用 → 打开文件** 导入 `.conf`、YAML 或 JSON 文件。在 Android 上打开 **更多 → 自己的服务器或代理**，然后粘贴内容，或点按 **扫描二维码**、**打开文件**。
5. 点击 **检查并连接**。如果以前设置了直连例外网站（例如银行网站），请到 **所有方式与设置 → 选择哪些网站走连接 → 除以下网站外的全部** 中添加（[选择哪些连接通过 VPN](whole-computer.zh-CN.md)）。

## 如果还是不行

- **应用无法识别文件。** 我们的引擎不支持 `.ovpn`、IKEv2 和 SoftEther 配置。请查看服务商是否提供 VLESS、Shadowsocks 或 WireGuard 导出格式。
- **没有服务器响应。** 请确认旧 VPN 已彻底关闭，且您的密钥没有过期（[连接自己的服务器](i-have-a-key.zh-CN.md)）。
- **想把 Proxy Workbench 本身迁到另一台电脑。** 请改看[换一台电脑继续使用](new-computer.zh-CN.md)。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
