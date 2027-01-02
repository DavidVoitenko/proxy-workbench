---
layout: guide
lang: zh-CN
title: "将 Home Assistant 用作 VPN 代理"
description: "构建本地 Home Assistant 应用，并将支持 HTTP 或 SOCKS5 代理设置的设备连接到您自己的 VLESS 服务器。"
entrance: open
order: 34.2
---

# 将 Home Assistant 用作 VPN 代理

[English](home-assistant-vpn.md)

请在 64 位 Intel、AMD 或 ARM 电脑上运行带 Supervisor 的 Home Assistant OS 时使用此方法。设备或应用需要填写代理地址、用户名和密码。只有发往此代理的请求才会走代理。其他应用、DNS 和 UDP 仍可能直接连接。如果您的电视只能填写网关和 DNS，请改用[有线 Linux 网关](home-gateway.zh-CN.md)。

这个本地应用与网关使用同一个容器镜像。Supervisor 会为它分配内部网络，不会改动 Home Assistant 的路由和 DNS。[监控面板](../automation/home-assistant.md)是另一个单独的应用。

## 本地安装

1. 在已安装 Proxy Workbench 的电脑上，进入一个可写的文件夹并运行以下命令。请使用一个新的文件夹名称。

   ```sh
   python -m proxy_workbench.vpn.home_assistant pw_home
   ```

   将整个文件夹（包括 `.dockerignore` 和 `translations`）复制到 Home Assistant 的 `/local_apps/pw_home`（原为 `/addons/pw_home`），例如通过 Samba 共享。不要把密钥放进这个文件夹。
2. 打开 **Settings → Apps → App store**（原为 **Add-ons**）。在菜单中检查更新，在本地应用中找到 **Proxy Workbench Home**，然后选择 **Install**。构建过程需要当前版本已发布的镜像。请参阅 [Supervisor 说明](https://developers.home-assistant.io/docs/apps/tutorial/)。
3. 打开 **Configuration**。在 `server` 中粘贴一条使用 TLS 或 Reality 的个人 VLESS 链接，并将 `password` 设为 12 到 255 个不含空格的可打印 ASCII 字符组成的随机新密码。请保护好设置和备份的访问权限，其中包含这两项机密信息。仅在可信的家庭网络中操作：如果 `7890` 端口空闲，将 `7890/tcp` 的宿主机端口设为 `7890`，将 `enabled` 设为 true，保存并点击 **Start**。应用需要手动启动，每次启动都会将 VPN 组件下载到一个新的临时文件夹中。

## 连接一个应用并检查

在客户端中选择 HTTP 代理或 SOCKS5。填入 Home Assistant 的本地地址、所选端口、用户名 `workbench` 和您的新密码。使用 SOCKS5 时，如果有远程 DNS 选项，请开启它。密码会在本地网络中明文传输，请勿向互联网开放此端口。请关闭客户端自动回退到直连的选项。

在该应用中[检查地址](check-connection.zh-CN.md)。停止 Home Assistant 应用后，再打开一个新页面。如果页面仍能加载，请检查客户端是否自动切换到了直连。

## 撤销

将客户端恢复为原来的代理设置。停止应用，关闭 `enabled`，清空宿主机端口并保存。如果不再需要，请删除机密信息或卸载该应用。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
