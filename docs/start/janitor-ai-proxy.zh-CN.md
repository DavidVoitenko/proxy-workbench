---
layout: guide
lang: zh-CN
title: "Janitor AI 的 Proxy：是模型地址，不是网络代理"
description: "为什么 IP:port 代理不适用于 Janitor AI 的 Proxy 标签页，以及应该填写什么。"
entrance: open
order: 6.5
---

# Janitor AI 的 Proxy：是模型地址，不是网络代理

[English](janitor-ai-proxy.md)

您搜索“Janitor AI 代理”时拿到的是 `IP:port` 地址，或者把 Proxy Workbench 的 `127.0.0.1` 地址填进 Janitor AI 的 **Proxy** 标签页后看到了报错。

在 Janitor AI（**API Settings → Proxy**）里，**Proxy** 指的是**兼容 OpenAI 的 AI 模型 API 地址**（例如 OpenRouter 等模型服务的 `https://` 网址），而不是 HTTP 或 SOCKS5 网络代理。

1. 把“网络访问”和“模型网址”分开处理。如果您的网络打不开 Janitor AI 网站本身，请先在 Proxy Workbench 中[一键连接](connect.zh-CN.md)浏览器。**不要**把 `127.0.0.1` 或网络代理填进 Janitor AI 的设置。
2. 选择一家提供 OpenAI 兼容聊天补全 API 的正规 AI 模型服务商（例如 [OpenRouter](https://openrouter.ai/) 或您信任的其他服务），并在账号里创建 API 密钥。请妥善保管这个密钥。
3. 从服务商的模型列表中原封不动地复制 **Model Name**（模型 ID），一个字符都不要改。
4. 在 Janitor AI 聊天页面打开菜单 → **API Settings → Proxy**，新增一条配置并填写：
   - **Model Name**：第 3 步中复制的准确模型 ID。
   - **Proxy URL**（API URL）：服务商的聊天补全接口地址（OpenRouter 为 `https://openrouter.ai/api/v1/chat/completions`，后面不要多加任何内容）。
   - **API Key**：第 2 步创建的 API 密钥。
5. 点击 **Save Settings** 并**刷新浏览器标签页**（`F5`）。不刷新的话，Janitor AI 可能会忽略新设置。

## 如果还是不行

- **报错 `401` 或 `403`。** 重新粘贴 API 密钥，确保前后没有多余空格，并在服务商账号中确认密钥仍处于启用状态。
- **报错 `404` 或找不到模型。** 确认 URL 以 `/chat/completions` 结尾（针对 OpenRouter），并且模型 ID 与服务商页面完全一致。
- **报错 `429`（请求频率受限）。** 免费模型档位通常有严格的调用限制；请稍等片刻，或换一个模型 ID。
- **Janitor AI 网站本身打不开。** 请参阅[ChatGPT 等 AI 服务无法打开](ai-services.zh-CN.md)或[网站或聊天应用打不开](site-does-not-open.zh-CN.md)。切勿通过不可信的免费代理发送付费 API 密钥（[使用 VPN 安全吗？](is-it-safe.zh-CN.md)）。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
