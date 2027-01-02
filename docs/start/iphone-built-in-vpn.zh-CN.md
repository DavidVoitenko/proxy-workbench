---
layout: guide
lang: zh-CN
title: "iPhone 内置 VPN：能做什么，不能做什么"
description: "在 Safari 中安装 VPN Gate 描述文件、手动切换服务器或移除描述文件，并了解何时使用自己的 IKEv2 服务器。"
entrance: open
order: 14.9
---

# iPhone 内置 VPN：能做什么，不能做什么

[English](iphone-built-in-vpn.md)

如果可以安装应用，请先试试[自动切换服务器的配置](iphone-auto-switch.zh-CN.md)。当前服务器停止响应时，它会自动切换。您也可以使用[自己的 IKEv2 服务器](iphone-own-server.zh-CN.md)。下面的 VPN Gate 方案既不需要安装应用，也不需要开发者账号。

## 用二维码传输自己的 IKEv2 描述文件

1. 将 iPhone 和电脑连接到同一个家庭网络。在 Proxy Workbench 中打开 **手机和其他设备 → iPhone 和 Apple TV → 内置 VPN**。
2. 如果应用中已经配置了 IKEv2 服务器，请选择目标设备。否则，请选择已有的 XML 格式 `.mobileconfig` 文件（不超过 256 KB）。描述文件中可能包含密码和证书，请只使用您自己服务器提供的文件。
3. 点击 **显示二维码**，不要向他人展示此二维码。在 5 分钟内用 iPhone 相机扫描并在 Safari 中打开。如果浏览器提示证书警告，请对照电脑屏幕核对地址和 SHA-256 指纹。如果不同或无法核对，请取消操作。链接在首次下载后会失效。
4. 允许下载后，打开 **设置 → 已下载描述文件**，检查服务器地址、证书和按需连接规则。在 8 分钟内安装描述文件并开启 VPN。之后就可以关闭电脑了。

点击 **取消下载** 可以撤回链接。如需移除已安装的描述文件，请打开 **设置 → 通用 → VPN 与设备管理**，选择该描述文件并轻点 **移除描述文件**。

## 连接 VPN Gate 之前

[VPN Gate](https://www.vpngate.net/en/) 的志愿者服务器由陌生人运营。他们可以看到您访问的网站地址和未加密的流量。VPN Gate [会保留至少三个月的连接日志](https://www.vpngate.net/en/about_abuse.aspx)。L2TP/IPsec 使用较旧的加密方式和公开的共享密钥。请避免通过此连接发送密码或银行信息。

开启此 VPN 时，描述文件会要求手机通过所选服务器发送所有流量。如果连接中断，流量可能不再经过 VPN。手机不会自动切换服务器，也不会自动更新此列表。

## 安装并选择服务器

1. 在 **Safari** 中打开[无需安装应用或使用 App Store](https://proxyworkbench.com/iphone.zh-CN.html#builtin)。展开该部分并轻点“**查看上次检查结果**”。查看检查日期和国家或地区。如果描述文件不可用，请参见下方的手动设置。
2. 轻点“**下载 VPN 描述文件**”。如果 Safari 将 `iphone-builtin.mobileconfig` 保存到了文件里，请在“下载”中打开它。轻点 **允许**。在 [8 分钟](https://support.apple.com/102400)内打开 **设置 → 已下载描述文件**。
3. 此描述文件未经签名。请确认“Proxy Workbench · VPN Gate”中只包含 VPN 连接，没有证书或设备管理设置。轻点 **安装** 并输入 iPhone 密码确认。
4. 打开 **设置 → 通用 → VPN 与设备管理 → VPN**。选择 VPN Gate 01 并开启 VPN。如需手动切换，请先关闭 VPN，选择其他条目后再重新连接。名称中的字母表示检查时的出口国家或地区。

如需断开连接，请关闭 VPN。如需移除此描述文件添加的全部条目，请前往 **设置 → 通用 → VPN 与设备管理**，选择“Proxy Workbench · VPN Gate”并轻点 **移除描述文件**。

## 如果没有成功

- **没有描述文件，或日期过旧。** 检查程序使用 [VPN Gate 列表](https://www.vpngate.net/api/iphone/)，并跳过仅限学术用途的服务器。它会分两轮（间隔一分钟）检查出口地址、国家或地区、网站响应和速度。如果通过检查的服务器少于三台，就会保留上一个可用的描述文件。服务器之后仍可能下线。如需更新手机上的列表，请下载并安装新的描述文件。
- **手动设置单个连接。** 在 [VPN Gate](https://www.vpngate.net/en/) 上找到标有 L2TP/IPsec 的公开服务器，阅读运营者的使用条款。在 VPN 列表中轻点“添加 VPN 配置”，选择 L2TP 并输入服务器地址。[公开的账户、密码和共享密钥](https://www.vpngate.net/en/howto_l2tp.aspx)均为 `vpn`。选择是否发送所有流量，然后保存。
- **无法连接。** 部分网络会屏蔽 L2TP/IPsec 或 IKEv2。请尝试其他服务器、[Wi-Fi 代理](iphone-dns-proxy.zh-CN.md)或 [iPhone 应用](iphone.zh-CN.md)。VLESS、VMess、Trojan、Shadowsocks、Hysteria 2、TUIC 和 WireGuard 需要安装应用才能使用。仅靠加密 DNS 并不是 VPN。

## iOS 支持哪些协议

[Apple 列出](https://support.apple.com/guide/platform-support/sup7e57396ba/web)的协议包括 L2TP、IPsec 和 IKEv2。对于 iOS 17 至 27，[Apple 描述文件规范](https://github.com/apple/device-management/blob/release/mdm/profiles/com.apple.vpn.managed.yaml)允许在一个手动安装的描述文件中包含多个 VPN 条目（`com.apple.vpn.managed`）。在 Linux 上通过检查并不能保证您的 iPhone 一定能连接成功。

对于 L2TP over IPsec，[Apple 文档](https://support.apple.com/guide/deployment/depae3d361d0/web)说明其使用 MS-CHAPv2 密码和共享密钥。手机会与服务器协商加密方式，L2TP 描述文件无法指定加密算法。检查程序使用 AES-128 或 AES-256 搭配 SHA-1。Apple 未明确确认这种 L2TP 配置支持按需连接，请手动连接。

如需自动连接，请使用来自可信服务器、兼容当前系统的 IKEv2 描述文件。手动设置时，在“添加 VPN 配置”中选择 IKEv2，填写服务器地址、远程 ID 和账户信息。在当前系统上请使用 AES 和 SHA-2。从 iOS 26 开始，Apple 已从 IKEv2 描述文件设置中移除了 DES、3DES 和 SHA-1。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目团队。
