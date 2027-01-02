---
layout: guide
lang: zh-CN
title: "平板电脑 VPN：Android 和 iPad"
description: "在 Android 平板（Android 8 或更新）上安装 Workbench VPN，或在 iPad 上使用免费的 App Store 应用配合我们的公开列表。"
entrance: open
order: 3.5
---

# 平板电脑 VPN：Android 和 iPad

[English](tablet.md)

可以，它支持平板电脑。Android 平板（Android 8 或更新版本）可直接运行我们免费的 **Workbench VPN** 应用。iPad（iPadOS 15 或更新版本）可以通过免费的 App Store 应用配合我们的公开服务器列表连接，也可以通过电脑或 Android 手机连接。

**需要的按钮：连接**

## 在 Android 平板上

需要 Android 8 或更新版本，无需账号。

1. 在平板上打开[下载页面](https://proxyworkbench.com/download.zh-CN.html#android)，点按 Android 安装文件（`.apk`）。优先选择 `ARM64`；如果平板拒绝安装，请改用 `ARMv7`（在 Chromebook 或模拟器上使用 `x86-64`）。
2. 打开下载的文件。提示时允许浏览器安装应用，然后点按 **安装**。
3. 打开 **Workbench VPN**，点按 **开始**，再点按 **连接**。
4. 选择 **了解并连接** 以包含陌生人的免费服务器，或选择 **不使用他人的服务器** 跳过它们。
5. 确认 Android VPN 权限请求（[Google](https://support.google.com/android/answer/9089766)）。
6. 等到显示 **已连接** 后，在 Android 设置中关闭浏览器的安装未知应用权限。

有关 Android 安装错误（包括三星 **Auto Blocker**）、USB 安装及其他选项，请参阅[在 Android 手机上打开被屏蔽的网站](phone-android.zh-CN.md#does-not-install)。

## 在 iPad 上

我们的应用不在 App Store 中。请改为安装一款免费的第三方应用（非本项目开发），并添加我们每 3 小时检测一次的公开服务器列表：

1. 从 [App Store](https://apps.apple.com/app/id6596777532) 安装 **Hiddify Proxy & VPN**（开发者 Holistic Resilience，需要 iPadOS 15.5 或更新版本）。如果您所在地区没有，请从 [App Store](https://apps.apple.com/app/id6472431552) 安装 **Karing**（开发者 Supernova Nebula LLC，需要 iPadOS 15.0 或更新版本）。
2. 在 iPad 上打开[服务器页面](https://proxyworkbench.com/servers.zh-CN.html)，滚动到 **国家/地区**。
3. 如果使用 Hiddify，请在服务器页面中除您所在国家或地区以外的任意一行点按 **Hiddify**，确认 **添加配置？** → **确定**，然后点按 **点击连接**。如果使用 Karing，请点按 **复制链接**，并按 [iPhone 和 iPad 指南](iphone-without-computer.zh-CN.md#如果您的-app-store-中没有-hiddify)中的步骤导入。
4. 在 iPadOS 提示时允许添加 VPN 配置（[Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)），等待显示 **已连接**。

您也可以[通过电脑](phone-iphone.zh-CN.md)或[从 Android 手机](android-hotspot-vpn.zh-CN.md)连接 iPad。

## 注意事项

- 免费服务器属于陌生人，服务器所有者能看到您打开了哪些网站。浏览网站和看视频可以，但不要用于输入密码、登录银行或处理文件。请参阅[它安全吗？](is-it-safe.zh-CN.md)。
- 要在 Android 设备之间迁移您自己的服务器，请使用 **更多 → 迁移到另一部手机**（同样适用于平板）。
- 免费服务器时有时无，随时可能失效。如需每天稳定连接，请添加[自己的服务器](i-have-a-key.zh-CN.md)或[自己的代理](own-proxy.zh-CN.md)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
