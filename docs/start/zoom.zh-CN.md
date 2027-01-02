---
layout: guide
lang: zh-CN
title: "Zoom 与视频会议"
description: "解决 Zoom 通话卡顿或无法加入会议的问题，并挑选适合视频会议的服务器。"
entrance: open
order: 32
---

# Zoom 与视频会议

[English](zoom.md)

在您的网络中，Zoom 会议卡顿、声音中断或无法连接。

## 操作步骤

1. [Zoom 网络指南](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548)建议让实时音视频绕过网页代理，因为代理会增加延迟。如果您同意让 Zoom 看到您的 IP 地址，可以通过[只让一个程序走 VPN](one-program.zh-CN.md)将其排除。
2. 如果您的网络屏蔽了 Zoom，请打开 Proxy Workbench，选择 **互联网**，点击 **连接**，再开启 **整台电脑**（[选择走 VPN 的内容](whole-computer.zh-CN.md)），让 Zoom 的 UDP 媒体流（按 [Zoom 支持](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548)说明为 3478、3479 以及 8801 至 8810 端口）走 VPN。
3. 在 **国家** 中选择较近的国家（[选择国家](choose-country.zh-CN.md)）。
4. 开会前点击 **速度与纯净度**，检查速度和稳定性（[检查速度与地址](check-connection.zh-CN.md)）。
5. 先加入一个简短的测试通话，检查麦克风和摄像头。

## 在 Android 手机上

1. 打开 [Workbench VPN](phone-android.zh-CN.md)，点按 **用途：全部**，选择 **通话**。
2. 点按 **连接**；如果声音卡顿或有延迟，请在 **更多** → **游戏和通话** 中检查 UDP 延迟。

免费公共服务器可能会在通话中途变慢或断开。对于工作通话或长时间会议，[自己的服务器](own-server.zh-CN.md)会更稳定。

## 如果还是不行

- 音频或视频卡顿。请选择更近的国家或点击 **另一台服务器**，并在通话时关闭高清视频。
- Zoom 显示网络错误。请确认已开启 **整台电脑**。在公司或学校网络中，严格的防火墙可能会完全拦截 UDP。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
