---
layout: guide
lang: zh-CN
title: "Discord：语音和屏幕共享"
description: "通过支持 UDP 的 VPN 解决 Discord 语音错误，并仅让 Discord 走 VPN。"
entrance: open
order: 33
---

# Discord：语音和屏幕共享

[English](discord.md)

Discord 聊天打不开、语音卡在 RTC 连接中或无路由，或者屏幕共享失败。

[Discord 语音连接错误](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors)说明，Discord 语音需要 UDP，只能在支持 UDP 的 VPN 上正常工作。仅限浏览器的代理无法转发 Discord 的语音流量。

## 仅让 Discord 走 VPN（Windows 和 Linux）

1. 打开 Proxy Workbench，选择 **互联网**。点击 **所有方式与设置**，再点击 **选择哪些网站走连接**。
2. 仅当其他程序可以使用您的真实地址时再继续。在 **程序** 下选择 **仅这些程序走 VPN**，点击 **选择程序** 并选中 Discord（如果更新后位于版本号文件夹中，请选中里面的 Discord 可执行文件）。
3. 开启 **整台电脑的所有程序（VPN）**，以便应用按程序分流并传输 UDP。
4. 点击 **保存**，然后点击 **连接**（[选择哪些流量走 VPN](whole-computer.zh-CN.md)）。

如果您的 Mac 没有程序选择器，语音通话时请开启 **整台电脑**，网页聊天时可使用 **仅我列出的网站**。

## 在 Android 手机上

1. 打开 [Workbench VPN](phone-android.zh-CN.md)，点按 **用途：全部**，选择 **通话**（或打开 **更多** → **游戏和通话**）。
2. 点按 **连接**。如果您同意让其他应用直接连接并向网站暴露您的地址，请打开 **更多 → 使用 VPN 的应用 → 仅所选应用**，只保留 Discord 处于选中状态。
3. 返回并在提示时点按 **立即重新连接**。如果 Android 阻止无 VPN 连接，其他应用将无法访问互联网。

有些免费服务器会屏蔽 UDP。长时间通话和屏幕共享时，可以考虑使用[您自己的服务器](own-server.zh-CN.md)。不要在免费公共服务器上输入 Discord 密码（[这安全吗？](is-it-safe.zh-CN.md)）。

## 如果还是不行

- 语音一直卡在 RTC 连接中或无路由。确认已开启 **整台电脑**，然后点击 **更换服务器** 查找支持 UDP 的服务器。
- 更新后 Discord 停止工作。更新可能会移动程序文件。删除旧条目并重新选择新的 Discord 文件。
- 语音只在浏览器中可用。请按 [Discord 支持](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors)的建议检查本地防火墙或杀毒软件对 Discord 的规则。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
