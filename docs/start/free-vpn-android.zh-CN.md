---
layout: guide
lang: zh-CN
title: "免注册免费 Android VPN（APK 下载）"
description: "在 Android 8 及以上设备上直接通过 APK 安装 Workbench VPN，无需注册账号、无广告、权限极少。"
entrance: open
order: 63
---

# 免注册免费 Android VPN（APK 下载）

[English](free-vpn-android.md)

**Workbench VPN** 是一款适用于 Android 8 及以上手机和平板的免费开源应用（GPL-3.0）。它不需要注册账号，没有广告，不需要电脑，点一下就能连接。

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.zh-CN.html">下载 Proxy Workbench</a></p>

## 如何在 Android 上安装并连接

1. 在手机上打开[下载页面](https://proxyworkbench.com/download.zh-CN.html#android)，下载 `.apk` 文件。`ARM64` 适用于绝大多数较新的手机；旧设备和部分电视盒子需要 `ARMv7`。
2. 打开下载好的文件。Android 提示时，允许浏览器安装应用，然后点按 **安装**。
3. 打开 **Workbench VPN**，点按 **开始**，再点按 **连接**。阅读关于免费服务器的提示，然后选择 **了解并连接** 或 **不使用他人的服务器**。
4. 确认 Android 的 VPN 提示。看到 **已连接** 后，就可以打开需要的网站或应用。
5. 完成后，打开 Android 设置，搜索“未知应用”，关闭浏览器的安装未知应用权限。

包含 **国家**、**用途**（视频、通话、游戏、人工智能）、**封闭** 和 **双重** 防护以及 **共享 VPN** 的完整说明见 [Android 手机指南](phone-android.zh-CN.md)。免费服务器由陌生人运行，请不要通过它们登录银行或输入密码（[它安全吗？](is-it-safe.zh-CN.md)）。

## 为什么提供 APK 而不是上架 Google Play？

本应用作为已签名的 APK 发布在 GitHub Releases 上，并附带 SHA-256 校验值，无需商店账号，也没有广告。请始终只从项目下载页面获取，切勿使用聊天里转发的文件。如果 Android 对未验证应用要求开发者验证，也可以[通过 USB 数据线安装](phone-android.zh-CN.md#by-cable)。

## 需要哪个 Android 版本和哪些权限？

需要 Android 8 及以上版本。它只申请 VPN 权限、扫描二维码时才用到的相机权限，以及安装自身更新的权限。它绝不申请通讯录、位置、文件或短信权限（[权限说明](android-permissions.zh-CN.md)）。

## 如何让银行应用不走 VPN？

打开 **更多 → 使用 VPN 的应用**，在列表中关闭银行应用。您还可以按名称搜索应用，并让 Android Auto、短信/RCS 或 Wi-Fi 通话绕过 VPN。

## 如果还是不行

- **Samsung 阻止安装。** 安装期间请在 **设置 → 安全和隐私** 中关闭 **Auto Blocker**，安装完成后再重新打开。
- **“解析软件包时出现问题。”** 请检查 **设置 → 关于手机**：需要 Android 8 或更高版本。旧手机可以使用电脑共享出来的 VPN（[详情](tv-console-router.zh-CN.md)）。
- **“应用未安装：应用与您的手机不兼容。”** 请尝试下载页面上的 `ARMv7` APK（Chromebook 或模拟器请选 `x86-64`）。
- **另一个 VPN 正在运行。** Android 同一时间只能运行一个 VPN。请先断开其他应用。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
