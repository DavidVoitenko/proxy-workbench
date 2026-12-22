---
layout: guide
lang: zh-CN
title: "ChatGPT 等 AI 服务无法打开"
description: "选择需要使用的服务。应用会寻找它们确实允许访问的线路，并为您连接。"
entrance: open
order: 5
---

# ChatGPT 等 AI 服务无法打开

[English](ai-services.md)

AI 服务可能打开了页面，却仍然拒绝您所在的地区或当前地址。应用会按各服务自己的规则逐一检测，所以如果页面提示“您所在的国家或地区不可用”，就不算能正常访问。应用支持 ChatGPT、Claude、Gemini、Copilot、Grok、Perplexity、DeepSeek、Midjourney 和 Mistral。

**需要的按钮：查找线路并连接**

## 操作步骤

1. 打开 Proxy Workbench，在左侧选择 **开放互联网**。还没有应用？[下载应用](https://davidvoitenko.github.io/proxy-workbench/download.zh-CN.html)，并[安全地打开](../download-warnings.md#if-your-system-warns-about-a-download)。
2. 点击 **打开 AI 服务**。
3. 勾选需要的服务。只选需要的服务：选得越多，越难找到一个能同时访问它们的地址。
4. 点击 **从此处检测**。如果都显示 **可用**，问题不在网络，您也不需要做别的。
5. 点击 **查找线路并连接**。应用会先尝试您的服务器；使用他人的服务器前会征求您的同意。
6. 等每项所选服务都显示 **可用**，再打开服务并照常登录。

<img src="../assets/screenshots/open/ai-services.webp" alt="显示检测结果的 AI 服务列表" width="440">

## 检测结果是什么意思

- **可用。** 此地址可以访问该服务。应用不会替您登录，因此无法查看账户限制。
- **此地址所在地区不可用。** 您需要另一个国家或地区的服务器。
- **此地址被拒绝。** 所在地区可以使用，但服务屏蔽了这个具体地址。换一个地址可能就行。
- **服务暂时不可用。** 等一会儿再试。
- **无法确定。** 请在浏览器中打开服务查看。

**请留意。** 换到其他国家或地区不会改变服务条款，服务仍可能限制您的账户。OpenAI 和 Anthropic 公布了支持地区列表：[ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries)、[Claude](https://www.anthropic.com/legal/supported-regions)。

## 如果还是不行

- **“没有服务器能打开您需要的所有网站”。** 少选几项服务再试。列表会显示是哪一项拒绝了连接。
- **应用显示“可用”，但浏览器要求确认您不是机器人。** 请在浏览器中自行确认。应用不会代您操作。
- **刚才可以，现在不行了。** 服务屏蔽了这个地址。再次点击 **查找线路并连接**。
- **经常发生这种情况。** 这些服务会屏蔽许多免费地址。[自己的服务器或代理](own-server.zh-CN.md)更稳定，地址也不会变。
- **您习惯使用终端。** `proxy-workbench unblock check` 会从此处检测；`proxy-workbench unblock up --auto --for chatgpt` 会查找线路。检测所有服务时，输入 `ai`。
