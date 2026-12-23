---
layout: guide
lang: zh-CN
title: "不用网络，把应用和密钥传给别人"
description: "用 U 盘把应用和您的密钥带到另一台电脑上。"
entrance: open
order: 11
---

# 不用网络，把应用和密钥传给别人

[English](without-internet.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **需要比 3.3.3 更新的版本。** 版本号写在应用页面的最下方。如果[版本列表](https://github.com/DavidVoitenko/proxy-workbench/releases)里没有更新的版本，应用里就还没有这些按钮。
<!-- {% endcomment %} -->

对方打不开下载页面，也打不开带密钥的消息。那就用 U 盘把应用和密钥都带过去。密钥放在一个有密码的文件里。

> **有人给您带来了 U 盘？** 只收您认识的人给的 U 盘。陌生人 U 盘里的程序，可以在您的电脑上做任何事。送 U 盘的人要先检查应用，请看第 1 步。

**要找的按钮：生成文件**

## 在您的电脑上

1. 从[下载页面](https://davidvoitenko.github.io/proxy-workbench/download.zh-CN.html)下载对方电脑要用的应用，选 Windows 版或 Mac 版，并[核对它的校验和](../download-warnings.md#step-2-compare-the-checksum)（英文页面）。然后把文件复制到 U 盘。
2. 在 Proxy Workbench 中选择 **开放互联网**，再选择 **手机和其他人** 和 **离线传递应用和密钥**。
3. 在 **传递哪些密钥** 中选择一个密钥，或者选择所有能用的密钥。
4. 点击 **生成文件**。您会看到一个以 `.pwopen` 结尾的文件放在哪里，还有它的密码。
5. 把这个文件复制到 U 盘。把密码写在纸上，不要和 U 盘放在一起。

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: 密钥文件已保存，应用显示它的密码 -->

## 在另一台电脑上

1. 把应用从 U 盘复制到电脑上，然后[按说明安全地打开它](../download-warnings.md#step-3-open-the-file)（英文页面）。`.pwopen` 文件也要复制过来。
2. 在应用中进入同一个地方，点击 **我收到了一个文件**。
3. 点击 **您收到的文件（.pwopen）** 一栏，然后选择文件。
4. 输入密码。点击 **检查文件**，再点击 **添加密钥并保存文件**。
5. 点击 **连接**。

第一次连接时，仍然要从 GitHub 下载大约 20 MB，所以那台电脑需要连一次不受限制的网络。

## 如果没有成功

- **找不到保存好的文件。** 它所在的文件夹可能是隐藏的。请点击路径旁边的 **复制**。在 Mac 上，在“访达”中按 Cmd+Shift+G，然后粘贴。在 Windows 上，把路径粘贴到任意文件夹的地址栏，删掉末尾的文件名，再按回车键。
- **“连接组件下载失败”。** 那里打不开 GitHub。请让那台电脑连一次别的网络，例如在朋友家里。
- **密码不对。** 请和纸上写的一组一组地核对。密码里不会出现字母 I、L、O、U。
- **两台设备在同一个房间里。** 用 **通过 Wi-Fi 分享** 也能做到，不需要 U 盘。
- **对方用的是手机。** 用数据线把 Android 文件复制到手机上。它[没有密钥也能用](phone-android.zh-CN.md)。要给 iPhone 传密钥，可以用[您屏幕上的二维码](phone-iphone.zh-CN.md)。

没有成功？请询问 AI，或写信给[项目支持](https://github.com/DavidVoitenko/proxy-workbench/discussions)。
