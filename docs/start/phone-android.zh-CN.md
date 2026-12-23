---
layout: guide
lang: zh-CN
title: "在 Android 手机上打开被屏蔽的网站"
description: "安装一个应用，点一个按钮。刚开始不需要电脑、密钥或账号。"
entrance: open
order: 5
---

# 在 Android 手机上打开被屏蔽的网站

[English](phone-android.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **需要比 3.3.3 更新的 Workbench VPN。** 3.3.3 版只能配合您自己的 Trojan/TLS 服务器使用，没有下面说的按钮。如果[版本列表](https://github.com/DavidVoitenko/proxy-workbench/releases)里没有更新的版本，请等下一个版本。
<!-- {% endcomment %} -->

手机有专门的应用，叫 Workbench VPN。刚开始不需要电脑、密钥或账号。它适用于 Android 10 或更新系统的手机。

**要找的按钮：开启（Turn on）**

## 操作步骤

1. 在手机上打开[下载页面](https://davidvoitenko.github.io/proxy-workbench/download.zh-CN.html)，点按 Android 文件。文件名以 `.apk` 结尾。只从这里下载，千万不要用聊天里发来的文件。
2. 打开下载好的文件。Android 会问是否允许浏览器安装应用。请允许，然后点按 **安装**。
3. 把这个权限收回来：在手机设置里搜索“未知应用”，选择您的浏览器，关闭权限。这样，就没有网站能用这种办法往您的手机里塞应用了。
4. 打开 **Workbench VPN**，找到 **开放互联网（Open internet）** 这一栏，点按 **开启（Turn on）**。
5. Android 会警告说，这个应用可以监控您的网络流量。它对每个 VPN 都这么说。请同意。应用会显示 **绕过已开启 · 不用服务器（Bypass is on · no server）**。
6. 打开之前打不开的网站。

<!-- screenshot: ../assets/screenshots/open/android-on.png | alt: 手机上的 Workbench VPN 显示：绕过已开启，不用服务器 -->

这个方法让过滤系统看不到网站的名称。您的 IP 地址，也就是您这条网络连接的编号，并没有变。所以有些网站还需要密钥。

## 如果还有网站打不开，就添加密钥

1. 在手机上复制[密钥](i-have-a-key.zh-CN.md)。
2. 点按 **添加链接或订阅（Add links or a subscription）**，再点按 **从剪贴板粘贴（Paste from the clipboard）** 和 **下一步（Next）**。应用会显示它找到了什么。在这里，密钥叫作“节点”（node）。
3. 点按 **添加节点（Add the nodes）**，再点按 **开启（Turn on）**。应用会显示 **已连接（Connected）**。

## 如果没有成功

- **手机对这个文件发出警告。** 应用不是从应用商店来的，出现“未知开发者”很平常。如果手机说出了病毒的名字，或者说这个应用有害，请停下来，不要关闭手机的保护功能。
- **文件装不上。** 请在设置的 **关于手机** 里查看，系统应为 Android 10 或更新版本。版本没问题？请把提示内容记下来，再[向我们提问](it-does-not-work.zh-CN.md)。
- **想知道哪些网站被屏蔽了。** 请先在应用里把绕过功能关掉，再点按 **测试绕过效果（Test the bypass）**。它会试着打开 YouTube、Discord 和 Instagram。
- **另一个 VPN 正开着。** Android 只允许开一个。请关掉另一个。
- **银行应用用不了。** 使用它时，请先点按 **关闭（Turn off）**。
- **只有银行和政务网站能打开。** 请看[只能打开少数获准的网站](allowed-sites-only.zh-CN.md)。
- **应用不太正常。** 请[告诉我们发生了什么](it-does-not-work.zh-CN.md)。这能帮助我们为其他人修好它。

没有成功？请询问 AI，或写信给[项目支持](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
