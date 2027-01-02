---
layout: guide
lang: zh-CN
title: "不用电脑在 iPhone 上使用免费 VPN"
description: "一键将我们的公开服务器列表添加到 App Store 免费应用中，在 iPhone 或 iPad 上打开被屏蔽的网站。"
entrance: open
order: 14
---

# 不用电脑在 iPhone 上使用免费 VPN

[English](iphone-without-computer.md)

我们在 App Store 没有自己的应用。请安装免费应用 sing-box 并添加我们的配置，或使用系统自带的 VPN。公共服务器由他人运营，我们不对这些服务器负责。

[sing-box · 可自定义的配置](iphone-auto-switch.zh-CN.md) · [无需安装应用或使用 App Store](iphone-built-in-vpn.zh-CN.md) · [将 Proxy Workbench 添加到主屏幕](iphone-home-screen.zh-CN.md)

## sing-box

在 Safari 中打开 [iPhone VPN 页面](https://proxyworkbench.com/iphone.zh-CN.html)。

1. 点按 **从 App Store 安装 sing-box**。如果已经安装，请继续下一步。
2. 保留 **所有国家和地区**，或点按 **选择国家或地区**。点按 **添加到 sing-box**，再点按 **打开**，确认导入。在 sing-box 中点按 **导入**，再点按 **创建**。
3. 首次使用时，在 sing-box 中点按 **安装网络扩展**，再点按 **允许**，并输入 iPhone 密码。选择新配置，点按 ▶︎。回到设置页面，点按 **检查 VPN**。

在 sing-box 中关闭 VPN 即可断开连接。如果又自动连上了，请在 VPN 设置中关闭 **按需连接**。

[您的 iPhone：一个适合您的方法](iphone.zh-CN.md) · [平板电脑 VPN：Android 和 iPad](tablet.zh-CN.md)

这些服务器由陌生人运营，他们能看到您访问了哪些网站。请不要通过它们输入密码或打开银行网站。

## 使用 Hiddify 设置

1. 从 [App Store](https://apps.apple.com/app/id6596777532) 安装 **Hiddify Proxy & VPN**，开发者为 Holistic Resilience。该应用免费，需要 iOS 或 iPadOS 15.5 或更新版本。
2. 打开 Hiddify。首次启动时，在 **地区**（Region）下选择您目前所在的国家或地区；如果没有列出，请选择 **其他**（Other），然后点按 **开始**（Start）。
3. 在 iPhone 上打开[服务器页面](https://proxyworkbench.com/servers.zh-CN.html)，向下滚动到 **国家/地区** 表格。在除您所在国家或地区以外的任意一行中点按 **Hiddify**，并允许打开该应用。
4. Hiddify 会询问 **添加配置？**（Add profile?）。点按 **确定**（OK），等待列表添加完成。
5. 点按圆形大按钮 **点击连接**（Tap to connect）。Hiddify 会自动选择最快的服务器。
6. iPhone 会询问是否允许添加 VPN 配置：点按 **允许**，然后输入您的 iPhone 密码。此操作只需完成一次。
7. 等到显示 **已连接**（Connected）后，打开之前打不开的网站。

要关闭 VPN，再点按同一个大按钮即可。免费服务器通常维持不了多久。如果网站打不开了，点按配置卡片上带两个箭头的按钮，Hiddify 就会获取新列表。

## 如果您的 App Store 中没有 Hiddify

应用是否上架取决于您的 Apple 账号所在的国家或地区。如果找不到 Hiddify，请使用 **Karing**（开发者 Supernova Nebula LLC，免费，需要 iOS 或 iPadOS 15.0 或更新版本）。

1. 从 App Store 安装 [Karing](https://apps.apple.com/app/id6472431552)。然后打开[服务器页面](https://proxyworkbench.com/servers.zh-CN.html)，在您需要的国家或地区那一行中点按 **复制链接**。
2. 打开 Karing，点按 **接受并继续**（Accept & Continue）。选择您的语言，然后点按右上角的 **下一步**（Next）。在 **国家与地区**（Country Or Region）下选择您目前所在的地方。之后直接点按 **下一步**，在最后一个页面点按 **完成**（Done），其他设置保持不变。添加列表的菜单会自动打开。
3. 点按 **从剪贴板导入**（Import From Clipboard），如果 iPhone 询问，请允许粘贴。
4. 在 **添加配置链接**（Add Profile Link）页面中，地址已经填好了。如果 **备注**（Remark）为空，请填写任意名称。点按右上角的对勾，等到显示 **添加成功**（Added successfully）后点按 **确定**（Ok）。
5. 点按左上角的箭头返回主屏幕，再点按底部带有红色盾牌的圆形按钮。iPhone 会询问是否允许添加 VPN 配置：点按 **允许**，然后输入您的 iPhone 密码。
6. 当盾牌变为绿色后，打开之前打不开的网站。

要关闭 VPN，再点按同一个盾牌即可。Karing 会每 12 小时自动更新一次列表。

## 如果没有成功

- **服务器页面上的 Hiddify 链接没有任何反应。** 点按同一行的 **复制链接**。然后在 Hiddify 中点按右上角的 **+**，再点按 **剪贴板**（Clipboard）。如果 iPhone 询问是否允许粘贴，请允许。
- **应用提示添加配置文件失败。** 在服务器页面上 **复制链接** 旁边有一个 **镜像** 链接，里面是同一份列表的另一个地址。长按该链接并复制，然后改为将其添加到应用中。
- **一直显示正在连接，或者之前能用但现在不能用了。** 列表中的免费服务器可能已失效，请获取新列表。在 Hiddify 中，点按配置卡片上带两个箭头的按钮。在 Karing 中，打开 **我的配置**（My Profiles），点按带箭头的云朵图标。还是不行？复制另一个国家或地区的链接，用同样的方法添加。在 Karing 中，请在 **备注**（Remark）里填写另一个名称。
- **已经连接，但某个网站打不开。** 请手动换一台服务器。在 Hiddify 中，点按大按钮下方的服务器卡片。在 Karing 中，点按最底部显示服务器的那一行。
- **您的 App Store 中既没有 Hiddify 也没有 Karing。** 应用是否上架取决于您的 Apple 账号所在的国家或地区。如果您能用电脑，可以试试[通过电脑的三种方法](phone-iphone.zh-CN.md)，其中包含完全不用应用的方法。
- **应用要求付费。** Hiddify Proxy & VPN 和 Karing 都是免费的。请在 App Store 中核对开发者名称（Hiddify 为 Holistic Resilience，Karing 为 Supernova Nebula LLC）：商店里有仿冒应用。

另请参阅：[自动切换服务器的 VPN 配置](iphone-auto-switch.zh-CN.md) · [五款免费应用对比表](iphone-apps.zh-CN.md) · [较旧的 iPhone 指南](iphone-old.zh-CN.md) · [iOS 更新后无法使用的排查](iphone-after-update.zh-CN.md)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
