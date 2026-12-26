---
layout: guide
lang: zh-CN
title: "WhatsApp 消息与通话"
description: "通过支持 UDP 的 VPN 解决 WhatsApp 通话问题，或运行官方 WhatsApp 聊天代理收发消息。"
entrance: open
order: 30
---

# WhatsApp 消息与通话

[English](whatsapp.md)

WhatsApp 消息发不出去，或者语音和视频通话一直显示重新连接并掉线。

## 在 Android 手机上通话和发消息

1. 打开 [Workbench VPN](phone-android.zh-CN.md)，点按 **用途：全部**，选择 **通话**，让应用挑选支持 UDP 且延迟低而稳定的服务器。
2. 点按 **连接**，确认已通过服务器连接，而不是显示 **不使用服务器**。
3. 如果通话仍然卡顿，请打开 **更多** → **游戏和通话**，点按 **查找游戏服务器** 来对比 UDP 响应时间。

## 在电脑上通话和发消息

1. 打开 Proxy Workbench，选择 **互联网**，点击 **连接**，并开启 **整台电脑**（[选择走 VPN 的内容](whole-computer.zh-CN.md)）。
2. WhatsApp 通话需要 UDP 和 TCP 端口 3478、3480 和 3484（[WhatsApp 通话常见问题](https://faq.whatsapp.com/1318057905455179)）。仅适用于浏览器的代理无法传输通话。

## 不在手机上开 VPN 的消息代理

1. 在装有 Docker 的 Linux 电脑上，使用 `proxy-workbench whatsapp-proxy`。先查看计划（`plan`），校验镜像，然后启动代理（`start`）并获取设置说明（`guide`）（[WhatsApp 代理指南](../gateway/whatsapp-proxy.md)）。
2. 请只在可信网络中使用。任何能访问开放端口的人都能使用这个代理。在手机上打开 WhatsApp 设置 → 存储空间和数据 → 代理，然后填入地址（[WhatsApp 代理常见问题](https://faq.whatsapp.com/520504143274092)）。

WhatsApp 内置的聊天代理只能传输文字和媒体文件，不支持语音或视频通话。消息仍由 WhatsApp 进行端到端加密。

## 如果还是不行

- 通话一直重新连接。部分免费服务器会拦截或丢弃 UDP。请点击 **另一台服务器** 或选择更近的国家。如果经常通话，使用[自己的服务器](own-server.zh-CN.md)会更稳定。
- WhatsApp 网页版正常，桌面应用不行。请确认已开启 **整台电脑**。
- 停止 Docker 代理后消息发不出去了。请在 WhatsApp 中关闭代理设置。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
