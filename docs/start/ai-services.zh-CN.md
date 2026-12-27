---
layout: guide
lang: zh-CN
title: "ChatGPT 等 AI 服务无法打开"
description: "选择需要使用的服务。应用会寻找它们确实允许访问的线路，并连接到服务。"
entrance: open
order: 6
---

# ChatGPT 等 AI 服务无法打开

[English](ai-services.md)

AI 服务可能打开了页面，却仍然拒绝您所在的地区或当前地址。应用会按各服务自己的规则逐一检测，所以如果页面提示“您所在的国家或地区不可用”，就不算能正常访问。应用支持 ChatGPT、Claude、Gemini、Copilot、Grok、Perplexity、DeepSeek、Midjourney 和 Mistral。

**需要的按钮：寻找方式并连接**

## 在电脑上

1. 打开 Proxy Workbench，在左侧选择 **互联网**。还没有应用？[下载应用](https://proxyworkbench.com/download.zh-CN.html)，并[安全地打开](../program/download-warnings.md#if-your-system-warns-about-a-download)。
2. 点击 **所有方式与设置**，再点击 **用于 AI 服务：ChatGPT、Claude、Gemini**。
3. 只选择需要的服务，然后点击 **从这里检查**。如果都显示 **可用**，问题就不在网络。
4. 点击 **寻找方式并连接**。应用会先尝试您自己的服务器；使用陌生人的服务器前会先征求您的同意。
5. 等到显示 **您已连接** 或 **已开启，不经过服务器**，然后打开服务并照常登录。

在您同意使用公共服务器后，应用还会读取服务器列表旁边的 `opens.json`（最多每三小时一次，超过 24 小时则忽略）。在 ChatGPT、Claude、Gemini 和 Copilot 下方，它会显示有多少个国家/地区允许访问，例如 **可在 55 个国家/地区中的 53 个打开**。如果所选国家/地区拒绝某项服务，它会建议其他国家/地区并提供切换按钮。搜索时，会先尝试所有所选服务都可打开的国家/地区，其次是状态未知的，最后才是被拒绝的。每台服务器在使用前仍会经过测试，您手动选择的国家/地区始终优先。

<img src="../assets/screenshots/open/ai-services.zh-CN.webp" alt="显示检测结果的 AI 服务列表" width="440">

## 在 Android 手机上

1. 在 [Workbench VPN](phone-android.zh-CN.md) 中点按 **更多**，再点按 **用于 AI 服务**。
2. 选择需要的服务。应用会寻找能同时访问这些服务的服务器并连接。

## 检测结果是什么意思

- **可用。** 此地址可以访问该服务。应用不会替您登录，因此无法查看账户限制。
- **此地址所在地区不可用。** 您需要另一个国家或地区的服务器。
- **此地址被拒绝。** 所在地区可以使用，但服务屏蔽了这个具体地址。换一个地址可能就行。
- **服务暂时不可用。** 等一会儿再试。
- **无法确定。** 请在浏览器中打开服务查看。

**请留意。** 换到其他国家或地区不会改变服务条款，服务仍可能限制您的账户。OpenAI 和 Anthropic 公布了支持地区列表：[ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries)、[Claude](https://www.anthropic.com/legal/supported-regions)。

## 如果还是不行

- **“应用提供的方式都打不开这些网站”。** 少选几项服务再试。提示会列出拒绝访问的服务。
- **应用显示“可用”，但浏览器询问您是否为真人。** 请在浏览器中自行确认。应用不会代您操作。
- **刚才可以，现在不行了。** 服务屏蔽了这个地址。再次点击 **寻找方式并连接**。
- **经常发生这种情况。** 这些服务会屏蔽许多免费地址。[自己的代理](own-proxy.zh-CN.md)更稳定，地址也不会变。
- **您习惯使用终端。** 使用 Python 软件包时，`proxy-workbench unblock check` 会从此处检测（在保存有最新 `opens.json` 时，也会显示相同的国家/地区数量和建议）；`proxy-workbench unblock up --auto --for chatgpt --system-proxy` 会查找线路并连接浏览器。检测所有服务时，输入 `ai`。使用 Windows 安装程序时，命令是 `proxy-workbench-cli`。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
