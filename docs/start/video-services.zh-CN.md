---
layout: guide
lang: zh-CN
title: "视频与流媒体服务"
description: "为视频挑选快速服务器，检查可打开的网站，了解流媒体为何屏蔽 VPN。"
entrance: open
order: 29
---

# 视频与流媒体服务

[English](video-services.md)

视频网站或流媒体应用一直缓冲、提示内容不可用，或要求您关闭 VPN 或代理。

出于地区版权限制，大型流媒体平台会主动屏蔽已知的 VPN 和数据中心地址。例如，[Netflix 帮助](https://help.netflix.com/en/node/277)说明了 VPN 和代理为何会触发代理错误，并指出含广告套餐和直播活动不支持 VPN。没有任何 VPN 能保证访问所有片库。

## 在电脑上

1. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有应用？[下载应用](https://proxyworkbench.com/download.zh-CN.html)，并[安全地打开](../program/download-warnings.md#if-your-system-warns-about-a-download)。
2. 点击 **国家**，选择需要的国家（[选择国家](choose-country.zh-CN.md)）。
3. 打开 **所有方式与设置** → **设置必须能打开的网站** → **哪些网站必须能打开？**，输入网站地址（例如 `youtube.com`），点击 **保存**，再点击 **连接**。
4. 点击 **速度与纯净度**，检查网速，以及该服务器地址是否被标记为代理（[检查速度与地址](check-connection.zh-CN.md)）。
5. 如果您使用的是桌面视频应用而不是浏览器，请开启 **整台电脑**（[选择走 VPN 的内容](whole-computer.zh-CN.md)）。

## 在 Android 手机上

1. 打开 [Workbench VPN](phone-android.zh-CN.md)，点按 **用途：全部**，选择 **视频**，让应用优先挑选更快、更稳定的服务器。
2. 如有需要，在 **国家** 中选择国家，再点按 **连接**。可在 **更多** → **可打开的内容** 中测试常用网站。

## 如果还是不行

- 服务提示您正在使用 VPN 或代理。免费公共服务器经常会被识别出来。请尝试 **另一台服务器**、改用[自己的代理](own-proxy.zh-CN.md)，或使用 **除以下网站外的全部**（但仅在您同意让该网站及其子域名看到自己 IP 地址的情况下才建议这样做）。
- 视频一直缓冲。在电脑上通过当前服务器[测试视频连接](../vpn/network-modes.md)。这会测量速度和卡顿情况，但无法检测您能否观看某部具体影片。
- 在电视或游戏机上观看。请查看[电视、游戏机或路由器](tv-console-router.zh-CN.md)。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
