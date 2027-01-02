---
layout: guide
lang: zh-CN
title: "Gemini 在使用 VPN 时也不可用"
description: "逐步检查服务器地址、浏览器 Cookie 和 Google 账号所属国家/地区。"
entrance: open
order: 28
---

# Gemini 在使用 VPN 时也不可用

[English](gemini.md)

即使已连接 VPN，Google Gemini 仍提示您所在的国家/地区不受支持或拒绝打开。

## 逐步检查内容

1. 在电脑上打开 **所有方式与设置**，再点击 **用于 AI 服务：ChatGPT、Claude、Gemini**，勾选 Gemini 并点击 **寻找方式并连接**（[ChatGPT 和其他 AI 服务](ai-services.zh-CN.md)）。在 Android 上打开 **更多** → **用于 AI 服务** 并选择 Gemini。
2. 在[连接检查页面](https://proxyworkbench.com/vpn-check.zh-CN.html)查看网站看到的国家/地区，并与 Google 的 [Gemini 支持国家/地区](https://support.google.com/gemini/answer/13594961)对比。
3. 在新的无痕窗口中打开 `gemini.google.com`，排除已保存 Cookie 的影响后再试。
4. 检查您的 Google 账号国家/地区、年龄要求和付款资料。Google 除了检查 IP 地址，还会检查账号归属以及工作、学校或 Family Link 规则。如果您已永久搬迁且显示的国家/地区有误，请查看 [Google 国家/地区关联表单](https://policies.google.com/country-association-form)。
5. 如果您使用 Gemini 移动应用，请注意其支持的国家/地区列表可能与网页版不同，还取决于您的 Google Play 国家/地区。

免费公共服务器经常被 Google 屏蔽或触发验证。不要通过陌生人运行的服务器输入您的 Google 密码（[它安全吗？](is-it-safe.zh-CN.md)）；如需经常登录，请使用[您自己的服务器](own-server.zh-CN.md)或[您自己的代理](own-proxy.zh-CN.md)。

## 如果还是不行

- 服务器被拒绝。点击 **更换服务器** 或在 **用于 AI 服务** 中选择其他国家/地区。
- 工作、学校或托管账号。无论您身处何处或是否使用 VPN，管理员都可能禁用了 Gemini。
- Google 要求验证您是真人。请在浏览器中自行完成验证。Proxy Workbench 绝不会替您完成。

遇到问题？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目团队。
