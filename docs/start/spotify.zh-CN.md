---
layout: guide
lang: zh-CN
title: "通过 Proxy Workbench 使用 Spotify"
description: "在电脑版 Spotify 中填入本地代理地址，或在 Android 上连接 Spotify。"
entrance: open
order: 25
---

# 通过 Proxy Workbench 使用 Spotify

[English](spotify.md)

Spotify 在您的网络中打不开，或者您只想让 Spotify 电脑版走 Proxy Workbench。

## 在电脑上

1. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有应用？[下载应用](https://proxyworkbench.com/download.zh-CN.html)，并[安全地打开](../program/download-warnings.md#if-your-system-warns-about-a-download)。
2. 点击 **所有方式与设置**，再点击 **选择哪些网站走连接**。
3. 如果您同意让其他应用继续走原来的网络并暴露您的真实地址，请选择 **仅我自己设置的程序**，然后点击 **保存**。如果其他应用也需要 VPN，请保持普通模式（见[让一个程序通过 VPN 连接](one-program.zh-CN.md)）。
4. 如有需要，请选择 **国家**。点击 **连接**。
5. 打开 **详细信息**，复制 **本地地址**（`127.0.0.1` 和端口号）。
6. 在电脑版 Spotify 中，打开个人资料菜单 → Settings，滚动到 Proxy settings，选择 HTTP 或 SOCKS5，填入 `127.0.0.1` 和该端口，然后重启 Spotify。

## 在 Android 手机上

Android 版 Spotify 没有代理设置栏。请打开 [Workbench VPN](phone-android.zh-CN.md)，在 **国家** 中选择受支持的国家，再点按 **连接**。

## Spotify 的规则说明

[Spotify 滥用检测](https://support.spotify.com/us/article/abuse-detection/)页面指出，VPN 或代理可能会触发保护错误，并要求用户将其关闭。您的账号国家或地区取决于注册地和付款方式（[Spotify 国家或地区设置](https://support.spotify.com/us/article/country-region-settings/)）。请勿通过免费公共服务器输入 Spotify 密码或银行卡信息（[安全吗？](is-it-safe.zh-CN.md)）。

## 如果还是不行

- Spotify 提示无法处理请求。如果共享地址被标记，请点击 **另一台服务器**，或改用[自己的代理](own-proxy.zh-CN.md)。
- 找不到代理设置，或者设置后无效。请将 Spotify 的代理改回 No Proxy 或 Auto-detect，再把 Proxy Workbench 切回 **全部** 并开启 **整台电脑**（[选择走 VPN 的内容](whole-computer.zh-CN.md)）。
- 关闭 Proxy Workbench 后 Spotify 无法使用。应用未运行时，请把 Spotify 的代理设置改回 Auto-detect 或 No Proxy。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
