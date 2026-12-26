---
layout: guide
lang: zh-CN
title: "从终端控制 Proxy Workbench"
description: "无需打开应用窗口，即可连接、检查状态和网站并断开连接。"
entrance: expert
order: 35
---

# 从终端控制 Proxy Workbench

[English](terminal-control.md)

您想在不打开窗口的情况下从终端连接、检查网站能否打开并断开连接，或者控制已经在运行的连接。

使用 Python 包时，命令为 `proxy-workbench`；使用 Windows 安装程序时，命令为 `proxy-workbench-cli`。

1. 如果缺少连接组件，先安装一次：`proxy-workbench unblock install`。如果下载被拦截，请使用 `--file FILE` 传入已保存的 Mihomo 压缩包或 `.pwopen` 文件。
2. 可选：使用 `proxy-workbench unblock add`（粘贴内容后按 Ctrl+D）或 `proxy-workbench unblock add --file FILE` 保存自己的密钥或代理。使用自动模式时可以跳过这一步。
3. 连接并保持此终端开启：

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   加上 `--agree` 可直接允许公共服务器而不再询问，使用 `--own` 则只用您自己的密钥。去掉 `--system-proxy` 只会提供本地 `127.0.0.1:PORT` 代理（HTTP 和 SOCKS5）。加上 `--try-minutes 5` 可在五分钟后自动断开。
4. 在第二个终端中检查状态和网站：

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   不填网站名时，`check` 会测试 AI 服务。
5. 在第一个终端中按 `Ctrl+C`，或在另一个终端中运行 `proxy-workbench unblock down` 来断开连接。
6. 用于脚本时，可给 `up`、`status`、`check` 或 `down` 加上 `--json`。

## 如果还是不行

- **缺少组件（`core_missing`）。** 请先运行 `proxy-workbench unblock install`，或在 `up` 中加上 `--archive FILE`。
- **没有保存密钥。** 运行 `proxy-workbench unblock add`，或在 `up` 中传入 `--auto --agree`。
- **另一个终端看不到连接。** 请给两条命令传入相同的 `--data FOLDER`。
- **崩溃后网络设置未恢复。** 运行 `proxy-workbench unblock recover`。
- **更多选项。** 请参阅 [Everything about the connection](../vpn/connection-control.md) 和 [A Linux server without a screen](../vpn/linux-server.md)。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
