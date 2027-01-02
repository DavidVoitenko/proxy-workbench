---
layout: guide
lang: zh-CN
title: "在 Mac 上通过 Proxy Workbench 使用 Safari"
description: "通过 macOS 系统代理设置让 Safari 经由 Proxy Workbench 连接，无需浏览器扩展。"
entrance: open
order: 41
---

# 在 Mac 上通过 Proxy Workbench 使用 Safari

[English](safari-mac.md)

您在 Mac 上使用 Safari，并希望它通过 Proxy Workbench 连接，因为我们的浏览器扩展适用于 Chrome 和 Firefox，而不是 Safari。

还没有应用？[在 Mac 上安装](mac.md)。

1. 在 Mac 上打开 Proxy Workbench，在左侧选择 **互联网**，然后点击 **连接**。
2. 等待显示 **您已连接** 或 **已开启，不经过服务器**。在默认的 **浏览器和大多数程序** 模式下，Proxy Workbench 会为您当前使用的网络服务设置 macOS 的 HTTP 和 HTTPS 代理，Safari 会自动使用该代理（[Apple 代理设置](https://support.apple.com/guide/mac-help/mchlp2591/mac)）。
3. 如果 macOS 提示输入管理员密码以更改网络代理设置，请在系统窗口中确认。
4. 打开 Safari，检查网站看到的地址（[检查网速和 IP 地址](check-connection.zh-CN.md)）。当应用显示 **已开启，不经过服务器** 时，网站看到的仍是您自己的地址。
5. 用完后，在应用中或 Mac 菜单栏时钟旁点击 **断开连接**。Proxy Workbench 会恢复之前的 macOS 代理设置。

不要通过陌生人的免费服务器输入密码或打开网银（[使用 VPN 安全吗？](is-it-safe.zh-CN.md)）。

## 如果还是不行

- **Safari 忽略代理或仍显示原来的国家。** 请前往 **系统设置 → Apple 账户 → iCloud → 专用代理** 查看 [iCloud 专用代理](https://support.apple.com/en-us/102602)，在使用 Proxy Workbench 时将其暂停，或者开启[**整台电脑**](whole-computer.zh-CN.md)。
- **想检查 macOS 应用了哪些设置。** 在 Safari 中打开 **Safari → 设置 → 高级 → 代理 → 更改设置**（[Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)）。
- **已开启另一个 VPN。** 请先断开它，或参考[浏览网页时保持另一个 VPN 开启](../vpn/connection-control.md#keep-another-vpn-on-while-browsing)。
- **崩溃后无法上网。** 重新打开 Proxy Workbench 让它恢复设置，或参阅[使用 VPN 后修复网络](fix-internet.zh-CN.md)。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
