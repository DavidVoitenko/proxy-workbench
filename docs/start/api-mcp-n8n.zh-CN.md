---
layout: guide
lang: zh-CN
title: "连接脚本、AI 智能体或 n8n"
description: "从本机地址获取一个能用的代理，再选择合适的方式连接更多功能。"
entrance: proxies
order: 23
---

# 连接脚本、AI 智能体或 n8n

[English](api-mcp-n8n.md)

这一页写给编写脚本或搭建自动化流程的人。您的脚本向您自己电脑上的应用发出请求，得到一个能用的代理。不会对外部网络开放任何东西。

请先[查找免费代理](find-free-proxies.zh-CN.md)，或者[检测您自己的列表](check-my-list.zh-CN.md)。免费代理是陌生人开的，所以不要通过它们发送密码或私人信息。

**需要的按钮：复制**

## 操作步骤

1. 打开 Proxy Workbench，在左侧选择 **网关**。
2. 打开 **更多设置**。在页面底部找到 **供您的程序使用的 API：** 这一行，点击 **复制**。
3. 把复制的地址粘贴到浏览器里。您会看到一个能用的代理。刷新页面就能得到另一个。
4. 在您的脚本里使用同一个地址：

   ```sh
   curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'
   ```

<!-- screenshot: ../assets/screenshots/open/api-line.png | alt: “供您的程序使用的 API”这一行和“复制”按钮 -->

## 需要更多功能时

- **用程序启动检测、读取结果。** 在页面上方打开 **高级模式**，进入 **API 密钥**，点击 **签发第一个密钥**。密钥内容只显示一次。接下来请看 [API 说明](../automation/api.md)（英文页面）。
- **AI 智能体。** 本机的 MCP 服务器会告诉它有多少代理能用、检测进行到哪一步。在您允许更多操作之前，它只能读取。[MCP 说明](../automation/mcp-status.md)（英文页面）
- **n8n。** 在您自己的 n8n 服务器上安装社区节点 `n8n-nodes-proxy-workbench`。[n8n 说明](../automation/n8n.md)（英文页面）

## 如果没有成功

- **浏览器显示错误，而不是代理。** 现在可能没有 SOCKS5 代理。请把地址里的 `socks5` 改成 `all`，或者重新查找。
- **浏览器打不开这个地址。** Proxy Workbench 必须在同一台电脑上运行。请核对端口是否与应用里的一致。
- **API 返回 403。** 这个密钥没有所需的权限。请签发另一个有这项权限的密钥。
- **您使用 Docker。** 在容器里，`127.0.0.1` 指的是容器自己。请看 [Docker 说明](../automation/docker.md)（英文页面）。
- **左侧名称不一样。** 这是因为开启了 **高级模式**。点击页面顶部的按钮，返回本页介绍的简洁视图。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
