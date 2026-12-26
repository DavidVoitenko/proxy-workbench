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

游戏或银行应用无法通过 VPN 使用？可以让它直接连接网络。也可以反过来，只让一个程序通过 VPN 连接。
## 在电脑上让一个程序绕过 VPN
1. 打开 Proxy Workbench，在左侧选择 <b>互联网</b>。还没有安装应用？请先[下载](https://proxyworkbench.com/download.zh-CN.html)，再[按说明安全地打开它](../program/download-warnings.md#if-your-system-warns-about-a-download)。
2. 点击 <b>所有方式与设置</b>，再点击 <b>选择哪些网站走连接</b>。
3. 在 <b>不使用 VPN 的程序</b> 下点击 <b>选择程序</b>，然后选择程序文件。设置会立即保存。
4. 如果这个程序还会启动另一个程序，例如从启动器打开游戏，也请把另一个程序加进来。
这些程序访问网站时会显示您的真实 IP 地址。开启 <b>始终隐藏我的地址</b> 后，程序列表会暂时不起作用。在 macOS 27 的 Mac 上没有这个按钮，因为系统无法区分不同程序。请改选 <b>除以下网站外的全部</b>，并填写网站。
## 在电脑上只让一个程序通过 VPN
1. 在同一页面选择 <b>仅我自己设置的程序</b>，然后点击 <b>保存</b>。
2. 点击 <b>连接</b>，再打开 <b>详细信息</b>。复制 <b>本地地址</b>。
3. 打开程序的设置，找到代理设置并填入这个地址。
浏览器和其他程序仍会像平时一样连接网络。
## 在 Android 手机上
1. 在 [Workbench VPN](phone-android.zh-CN.md) 中点 <b>更多</b>，再点 <b>使用 VPN 的应用</b>。
2. 关闭不需要通过 VPN 连接的应用。最多可以设置 50 个。
## 如果设置后没有效果
- <b>程序仍然通过 VPN 连接。</b> 先完全退出程序，再重新打开。在 Linux 上请选择程序本身的文件，通常位于 `/usr/lib` 或 `/opt`。Snap、Flatpak 和 AppImage 程序不支持这种设置。
- <b>程序所在的行显示“未找到”。</b> 程序可能在更新后换了位置。删除这一行，再重新选择程序。
- <b>程序里没有代理设置。</b> 使用[<b>整台电脑</b>](whole-computer.zh-CN.md)并把程序列在 VPN 外面，操作会更简单。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
