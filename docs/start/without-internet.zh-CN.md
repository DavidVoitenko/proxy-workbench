---
layout: guide
lang: zh-CN
title: "没有网络时传递应用"
description: "通过 Wi-Fi、验证码或 U 盘，把应用和服务器交给身边的人。"
entrance: open
order: 11
---

# 没有网络时传递应用

[English](without-internet.md)

对方打不开下载页面。您可以把应用和可用服务器直接交给对方。

> **有人把应用交给您？** 只从认识的人那里接收。陌生人提供的程序可能会对您的设备做任何事。

**需要的按钮：离线传递应用和密钥**

## 在同一个房间：通过 Wi-Fi

1. 打开 Proxy Workbench，在左侧选择 **开放互联网**。还没有应用？[下载应用](https://davidvoitenko.github.io/proxy-workbench/download.zh-CN.html)，并[安全地打开](../download-warnings.md#if-your-system-warns-about-a-download)。
2. 点击 **所有方式和设置**，再依次点击 **共享网络或传递应用** 和 **离线传递应用和密钥**。
3. 在 **为设备添加应用** 中选择对方设备的系统。
4. 点击 **通过 Wi-Fi 共享**。屏幕上会显示一个验证码和一个数字。
5. 对方连接到同一个 Wi-Fi，用相机扫描验证码并输入数字。
6. 对方从打开的页面下载并打开应用。

<img src="../assets/screenshots/open/handoff-page.webp" alt="供另一台设备使用的验证码和数字" width="440">

用 Android 手机操作更简单：点击 **更多**，再点击 **分享给亲友**。Wi-Fi 不需要连接互联网，使用手机热点就够了。

## 用 U 盘传递

1. 从[下载页面](https://davidvoitenko.github.io/proxy-workbench/download.zh-CN.html)下载适用于另一台电脑的应用。[核对校验和](../download-warnings.md#step-2-compare-the-checksum)，然后把文件复制到 U 盘。
2. 在应用的同一页面中，在 **要传递哪些密钥** 下选择服务器。
3. 点击 **生成文件**。应用会生成一个扩展名为 `.pwopen` 的文件，并显示密码。
4. 把文件复制到 U 盘。将密码写在纸上，分开保管。
5. 在另一台电脑上从 U 盘复制这两个文件，并[安全地打开应用](../download-warnings.md#step-3-open-the-file)。
6. 在应用的同一页面中点击 **别人给了我一个文件**，选择文件并输入密码。
7. 点击 **检查文件**，再点击 **添加密钥并保存文件**。然后点击 **连接**。

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: 文件已保存，应用显示文件密码 -->

**请留意。** 拿到您服务器的人可以像您一样使用它。只交给您信任的人。

## 如果还是不行

- **找不到保存的文件。** 点击文件路径旁的 **复制**。在 Mac 的 Finder 中按 Cmd+Shift+G 并粘贴路径。在 Windows 中，将路径粘贴到文件夹地址栏，删掉末尾的文件名，再按 Enter。
- **另一台电脑提示应用有部分内容未下载。** 这部分文件来自 GitHub，约 20 MB。让电脑连接一次可正常访问的网络；如果您已为那个系统添加应用，也可以点击 **从文件获取** 并选择 `.pwopen` 文件。
- **密码不对。** 按组与纸上的密码逐一核对。密码中不会出现字母 I、L、O 或 U。
- **浏览器提示网页证书有问题。** 这是正常的，因为网页就在您的电脑上。请核对数字。
- **对方使用 iPhone。** 请看[连接 iPhone](phone-iphone.zh-CN.md)。
