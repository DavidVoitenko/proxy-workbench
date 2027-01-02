---
layout: guide
lang: zh-CN
title: "在 Chromebook 上使用 VPN：代理或 Android 应用"
description: "通过手机或电脑的代理连接 Chromebook，或在非托管设备上通过 Linux 和 ADB 安装 Workbench VPN。"
entrance: open
order: 3.6
---

# 在 Chromebook 上使用 VPN：代理或 Android 应用

[English](chromebook.md)

您想在 Chromebook 上使用 VPN，但 ChromeOS 不能像 Android 手机那样直接点按安装 `.apk` 文件。

## 最简单的方法：使用手机或电脑的代理

不需要 Linux 或开发者选项（[ChromeOS Wi-Fi 设置](https://support.google.com/chromebook/answer/1047420)）：

1. 在同一个 Wi-Fi（不要用访客网络）的 [Android 手机](share-from-phone.zh-CN.md)或[电脑](tv-console-router.zh-CN.md)上开启共享。
2. 在 Chromebook 上，点击右下角时间 → 设置 → 网络 → Wi-Fi → 您的网络名称。
3. 展开“代理”。如需自动配置，且共享界面提供了完整的 `/proxy.pac` 链接，请粘贴该链接，然后跳到第 5 步。
4. 如需手动配置，请选择“针对所有协议使用相同的代理”，输入 Android 手机或电脑上显示的 **地址** 和 **端口**，用户名和密码留空。
5. 打开一个网站，然后在 Android 手机上点按 **允许**，或在电脑上点击 **是，允许**。

忽略代理的应用可能会暴露您的真实地址。使用完成后，请恢复原来的代理设置。

## 通过 Linux 和 ADB 安装 Android 应用

在支持 [Android 应用](https://support.google.com/chromebook/answer/7021273)和 [Linux](https://support.google.com/chromebook/answer/9145439) 的个人（非托管）Chromebook 上，您可以通过 [ADB 调试](https://chromeos.dev/en/android-environment/deploying-apps)安装 Workbench VPN：

开启 ADB 前请先备份本地文件。以后关闭该功能时，可能需要恢复出厂设置（Powerwash）。

1. 打开设置 → 开发者 → Linux 开发环境，选择“开启”。
2. 在 Linux 开发环境下，打开“开发 Android 应用”并开启“ADB 调试”。Chromebook 会重启。
3. 从[下载页面](https://proxyworkbench.com/download.zh-CN.html#android)下载 `.apk`：Intel/AMD Chromebook 请选 `x86-64`，ARM Chromebook 请选 `ARM64`。保存到“Linux 文件”中。
4. 在 Linux 终端中按需安装 `adb` 软件包。运行 `adb connect arc`，确认提示，然后运行 `adb install filename.apk`。
5. 从启动器打开 Workbench VPN，点按 **开始** 和 **连接**。

学校或公司的 Chromebook 通常会同时阻止修改代理和 ADB。

## 如果还是不行

- ADB 选项缺失或为灰色。学校或公司托管的 Chromebook 禁用了本地 ADB；如果允许请使用代理方式，或使用[搭配自有服务器的路由器](home-router.zh-CN.md)。
- 应用安装失败。请确认文件与处理器匹配（`x86-64` 或 `ARM64`）。
- 隐私提示。不要通过陌生人的免费服务器输入密码或登录银行（[这安全吗？](is-it-safe.zh-CN.md)）。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
