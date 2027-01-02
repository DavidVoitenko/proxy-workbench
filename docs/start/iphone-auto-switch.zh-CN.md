---
layout: guide
lang: zh-CN
title: "能自动切换服务器的 iPhone VPN"
description: "只需在免费应用里添加一次配置。此后，服务器列表会自动更新，当前服务器无响应时，应用会自动切换到可用的服务器。"
entrance: open
order: 14.05
---

# 能自动切换服务器的 iPhone VPN

[English](iphone-auto-switch.md)

免费服务器随时可能停止响应。我们的配置包含最多 48 台经过检测的服务器。添加配置后，应用会检查这些服务器的状态，自动切换到可用的服务器。配置也会自动更新。

## 从电脑设置

打开 **手机和其他设备 → iPhone 和 Apple TV → 自动切换服务器的 VPN**。在 iPhone 或 iPad 上安装免费应用 sing-box，首次打开时轻点 **安装网络扩展**（Install Network Extension），然后选择 **新建配置 → 扫描二维码**（New Profile → Scan QR Code）。[在 iPhone 或 iPad 上扫描二维码](phone-iphone.zh-CN.md)，保存配置，也可以按需将其[传输到 Apple TV](apple-tv.zh-CN.md)。在 Mac 上，点击 **复制链接**，然后将其粘贴到 Remote 类型的配置中。设置完成后，电脑就可以关机了。

## 设置步骤

在 Safari 中打开 [iPhone VPN 页面](https://proxyworkbench.com/iphone.zh-CN.html)。

1. 轻点“**从 App Store 安装 sing-box**”。如果已经安装，请继续下一步。
2. 保留“**所有国家和地区**”，或轻点“**选择国家或地区**”。轻点“**添加到 sing-box**”，再轻点“**打开**”，确认导入。在 sing-box 中轻点“**导入**”，再轻点“**创建**”。
3. 首次使用时，在 sing-box 中轻点“**安装网络扩展**”，再轻点“**允许**”，并输入 iPhone 密码。选择新配置，轻点 ▶︎。回到设置页面，轻点“**检查 VPN**”。

想为不同网站选择国家或地区，或拦截广告？请在第 2 步保留“**所有国家和地区**”，勾选“**可自定义的配置**”。此选项默认关闭。页面会检查 GitHub 上的列表。如果找不到这项配置，就会保留普通配置。取消勾选即可重新选择普通配置。

也可以选择 Karing、Hiddify 或 Clash Mi，按钮会显示相应的应用名称。sing-box 和 Clash Mi 支持“**可自定义的配置**”。

## 在同一个配置中调整设置

在 sing-box 1.14 中打开“**组**”（Groups），或在 Clash Mi 中打开代理组。原地址的普通配置保持不变。“**可自定义的配置**”会检测更多服务器，并通过 VPN 从 GitHub 下载广告列表。如果无法获取列表，首次启动可能会失败。

- “**国家/地区**”默认选中“**最快**”。每面旗帜代表该国家或地区的至少两台服务器，由应用自动选择。现在，国家或地区名称会按配置的语言显示。如果更新后原有的国家或地区代码变回“**最快**”，请按名称重新选择。网站分组也可能恢复为“**跟随全局**”。
- **网站**分为 YouTube、Instagram 和 Facebook、TikTok、X、Telegram、**ChatGPT 和其他 AI**、**电影和视频**、**音乐**、**游戏** 等组。您可以为每组选择国家或地区，也可以改回“**跟随全局**”。
- “**广告和跟踪**”默认选中“**显示**”。选择“**拦截**”可阻止连接到列表中的地址。视频里的广告仍可能播放。
- “**银行和商店**”默认选中“**通过 VPN**”。如果在这里或某个网站分组中选择“**直连**”，相应的网站就能看到您的 IP 地址。列表仅包含已知域名。其他地址和直接用 IP 地址连接的应用仍会走 VPN。
- “**双重保护**”默认关闭。请在 sing-box 主界面打开“**模式**”（Mode），或在 Clash Mi 中打开“**双重保护**”组。开启后，新连接会依次经过位于不同国家或地区的两台服务器。此时，您选择的国家或地区以及直连规则会暂时失效，sing-box 还会暂停拦截广告。如果没有可用的服务器组合，网站会等到有可用的组合再连接。我们会检查两台服务器是否有属于同一所有者的迹象，但无法核实每台服务器的归属。

切换模式后，请断开已有连接，再重新打开网站。要恢复初始设置，请关闭双重保护，并在每个组中选择第一项。要停止额外检测和列表下载，请切回普通配置。

## 让 VPN 自动连接

在 sing-box 中打开“**设置**”→“**按需启动**”，选择“**始终启动**”。这样，iPhone 从睡眠中唤醒或切换网络后就会重新连接 VPN。请参阅[让 VPN 自动连接的方法](iphone-auto-vpn.zh-CN.md)。

## 注意事项

- VPN 开启时，如果服务器停止响应，网站会等到有可用的服务器再连接。您明确设为“**直连**”的网站除外。
- 仍可访问同一 Wi-Fi 网络中的打印机和电视。
- 服务器由陌生人运营，他们能看到您访问了哪些网站。请勿通过这些服务器输入密码或使用网上银行。这些应用由其他开发者制作。

## 遇到问题时

- **显示的国家或地区没变？** 服务器可能就在您所在的国家或地区。请检查 sing-box 中的配置和 VPN 开关，换个国家或地区，再轻点“**检查 VPN**”。
- **没有网络？** 请连接 Wi-Fi 或开启蜂窝数据，然后轻点“**检查 VPN**”。
- **列表已超过一天未更新？** 轻点“**更新列表**”，然后在 sing-box 中更新配置。
- **轻点后什么都没打开。** 先安装应用，再轻点一次。
- **页面无法加载列表。** 展开页面底部的“**按钮没反应？**”，手动复制配置地址并粘贴到应用中。
- **应用仍在使用旧服务器。** 在 sing-box 中打开配置，开启“**自动更新**”（Auto Update）。

以下地址仅适用于包含所有国家和地区的普通配置。指定单个国家或地区，或使用“可自定义的配置”时，链接各不相同；请先在设置页面选好，再复制链接。

sing-box、Karing 和 Hiddify 的配置地址是 `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json`，Clash Mi 的配置地址是 `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml`。

另请参阅[不用电脑在 iPhone 上使用 VPN](iphone-without-computer.zh-CN.md) · [iPhone 免费应用](iphone-apps.zh-CN.md)。

在 sing-box 中关闭 VPN 即可断开连接。如果又自动连上了，请在 VPN 设置中关闭按需连接。

[将 Proxy Workbench 添加到主屏幕](iphone-home-screen.zh-CN.md) · [无需安装应用或使用 App Store](iphone-built-in-vpn.zh-CN.md) · [Telegram](iphone-telegram.zh-CN.md)

遇到问题？请询问 AI，或通过 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 联系项目团队。
