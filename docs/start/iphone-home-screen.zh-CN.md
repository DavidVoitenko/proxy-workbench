---
layout: guide
lang: zh-CN
title: "将 Proxy Workbench 添加到 iPhone 主屏幕"
description: "在 Safari 中添加图标，导入指定国家或地区的配置，通过快捷指令连接。您可以查看网站识别出的国家或地区，并保留上次的结果供离线查看。"
entrance: open
order: 14.06
---

# 将 Proxy Workbench 添加到 iPhone 主屏幕

[English](iphone-home-screen.md)

在 iPhone 或 iPad 上用 Safari 打开 [Proxy Workbench](https://proxyworkbench.com/my.zh-CN.html)。轻点“**分享 → 添加到主屏幕**”。如果看到“**作为网页 App 打开**”，请保持开启。轻点“**添加**”，然后在联网时轻点新图标。

我们负责查找、检测和更新服务器。负责开启 VPN 的是 [SagerNet 及其贡献者开发的 sing-box 应用](https://github.com/SagerNet/sing-box-for-apple)，采用 [GPL 3 或更高版本许可证](https://github.com/SagerNet/sing-box-for-apple/blob/main/LICENSE)。免费服务器由陌生人运营，他们可能看到您访问了哪些网站。请避免输入密码或使用网上银行。

## 首次连接

1. 轻点“**设置**”，再轻点“[**从 App Store 安装 sing-box**](https://apps.apple.com/app/id6785326793)”。如果已经安装，可跳过这一步。
2. 保留“**所有国家和地区**”，或轻点“**选择国家或地区**”。轻点“**添加到 sing-box**”，再轻点“**打开**”，确认导入。在 sing-box 中轻点“**导入**”，再轻点“**创建**”。
3. 首次使用时，在 sing-box 中轻点“**安装网络扩展**”，再轻点“**允许**”，并输入 iPhone 密码。选择新配置，轻点 ▶︎。回到设置页面，轻点“**检查 VPN**”。

想为不同网站选择国家或地区，或拦截广告？请在第 2 步保留“**所有国家和地区**”，勾选“**可自定义的配置**”。此选项默认关闭。页面会检查 GitHub 上的列表。如果找不到这项配置，就会保留普通配置。取消勾选即可重新选择普通配置。在 sing-box 中打开[组（Groups）](iphone-auto-switch.zh-CN.md)。如果两种配置都已添加，想恢复原来的设置时，在 sing-box 中切回普通配置即可。

## 用大按钮连接

1. 打开“**快捷指令**”，轻点“**+**”，搜索 **sing-box**。添加 **Start sing-box** 操作，选择刚用过的 Proxy Workbench 配置。
2. 将快捷指令命名为 **Proxy Workbench**。在“快捷指令”中运行一次，然后在 sing-box 中检查连接。
3. 在我们的网页 App 中打开“**一键连接**”，开启“**使用我的 Proxy Workbench 快捷指令**”。现在轻点“**连接**”就会[运行这条快捷指令](https://support.apple.com/en-us/guide/shortcuts/apd624386f42/ios)。iOS 可能会要求确认。关闭此选项，按钮会恢复为“**设置**”。要断开连接，请在 sing-box 中操作。

[Start sing-box](https://github.com/SagerNet/sing-box-for-apple/blob/main/IntentsExtension/ServiceIntents.swift) 适用于 iOS 16 及更高版本。能看到哪些操作取决于应用和 iOS 的版本。如果没有这项操作，在 iOS 16.4 或更高版本中可尝试 Apple 的[设定 VPN](https://support.apple.com/en-us/101583) 操作。选择“**连接**”和 **sing-box** VPN 配置。如果列表中没有这项配置，请先在 sing-box 中连接一次。导入链接只会添加配置。

要换个国家或地区，请添加新配置并在 sing-box 中选中它。如果快捷指令指定了配置，也要在其中改选新配置。

## 如何理解检查结果

轻点“**检查 VPN**”会向 Cloudflare 查询您的 IP 地址对应的国家或地区。请与您实际所在的国家或地区比较。如果保持页面打开并再次检查，页面还会比较两次的 IP 地址。结果仅供参考。VPN 可能使用您所在国家或地区的服务器，代理也能改变地址。只有 iOS 和 sing-box 能确认 VPN 开关的状态。要了解详情，请[检查连接](https://proxyworkbench.com/vpn-check.zh-CN.html)。

通过主屏幕上的图标打开页面，在“**添加到主屏幕**”下开启“**保留离线副本**”。等待页面显示“**可离线使用**”。设备会保存本页、所选配置的名称、上次检查时的国家或地区和时间，以及公开服务器的数量。不会保存您的 IP 地址。关闭该选项即可删除副本。Safari 和主屏幕图标可能各自保存设置。离线时显示的只是上次检查的结果。

## 遇到问题？

- **显示的国家或地区没变？** 服务器可能就在您所在的国家或地区。请检查 sing-box 中的配置和 VPN 开关，换个国家或地区，再轻点“**检查 VPN**”。
- **没有网络？** 请连接 Wi-Fi 或开启蜂窝数据，然后轻点“**检查 VPN**”。
- **列表已超过一天未更新？** 轻点“**更新列表**”，然后在 sing-box 中更新配置。

1. 如果导入失败，展开“**遇到问题？**”，复制地址并粘贴到 sing-box 中新建的远程配置里。将配置命名为 **Proxy Workbench**。
2. 如果快捷指令无法运行，请检查它的名称和配置。试试在 sing-box 中开启 VPN。
3. 更新国家或地区列表，试试其他配置。请参阅[不用电脑在 iPhone 上使用 VPN](iphone-without-computer.zh-CN.md)。

遇到问题？请询问 AI，或通过 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 联系项目团队。
