---
layout: guide
lang: zh-CN
title: "让一个程序通过 VPN 连接"
description: "让一个程序绕过 VPN，或只让指定的一个程序通过 VPN 连接。"
entrance: open
order: 9
---
# 让一个程序通过 VPN 连接

[English](one-program.md)

游戏或银行程序开启 VPN 后无法使用？可以让它直接联网。也可以反过来：只让一个程序通过 VPN 连接。

## 在电脑上让一个程序绕过 VPN

1. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有安装应用？请先[下载](https://proxyworkbench.com/download.zh-CN.html)，再[按说明安全地打开它](../program/download-warnings.md#if-your-system-warns-about-a-download)。
2. 点击 **所有方式与设置**，再点击 **选择哪些网站走连接**。
3. 在 **不使用 VPN 的程序** 下点击 **选择程序**，然后选择程序文件。设置会立即保存。
4. 如果这个程序还会启动另一个程序，例如从启动器打开游戏，也请把另一个程序加进来。

这些程序访问网站时，网站会看到您自己的地址。开启 **始终隐藏我的地址** 后，程序列表会暂时不起作用。在 macOS 27 的 Mac 上没有这个按钮，因为这台 Mac 无法区分不同程序。请改选 **除以下网站外的全部**，并填写网站。

## 在电脑上只让一个程序通过 VPN

1. 在同一页面选择 **仅我自己设置的程序**，然后点击 **保存**。
2. 点击 **连接**，再打开 **详细信息**。复制 **本地地址**。
3. 打开程序的设置，找到代理设置并填入这个地址。

浏览器和其他程序仍会像平时一样联网。

## 在 Android 手机上

1. 在 [Workbench VPN](phone-android.zh-CN.md) 中点按 **更多**，再点按 **使用 VPN 的应用**。
2. 关闭不需要通过 VPN 连接的应用。最多可以设置 50 个。

## 如果设置后没有效果

- **程序仍然通过 VPN 连接。** 先完全退出程序，再重新打开。在 Linux 上请选择程序本身的文件，通常位于 `/usr/lib` 或 `/opt`。Snap、Flatpak 和 AppImage 程序不支持这种设置。
- **程序所在的行显示“未找到”。** 程序可能在更新后换了位置。删除这一行，再重新选择程序。
- **程序里没有代理设置。** 使用[**整台电脑**](whole-computer.zh-CN.md)并将程序设为不使用 VPN，操作会更简单。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
