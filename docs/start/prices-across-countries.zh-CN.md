---
layout: guide
lang: zh-CN
title: "不用 VPN 比较不同国家的价格"
description: "无需 VPN 即可公开查看地区价格的地方，附官方商店和帮助页面链接。"
entrance: proxies
order: 24.5
---

# 不用 VPN 比较不同国家的价格

[English](prices-across-countries.md)

您想看看某款应用、订阅或设备在其他国家卖多少钱，又不想只为查公开价格就折腾 VPN。其实不少服务都会直接公开不同地区的商店页面或定价规则。

1. 打开浏览器的无痕（隐私）窗口，免得已登录的账号和 Cookie 把页面锁定在您的付款国家。
2. 查看不用 VPN 也能打开的官方页面：
   - **Apple**：[选择国家或地区](https://www.apple.com/choose-country-region/)和 [Apple 账户地区规则](https://support.apple.com/en-us/102400)。
   - **Spotify**：[选择国家或地区](https://www.spotify.com/select-your-country-region/)和[国家或地区设置](https://support.spotify.com/us/article/country-region-settings/)。
   - **Netflix**：[方案与价格](https://help.netflix.com/en/node/24926)（在帮助页面底部切换国家）。
   - **Steam**：[商店国家/地区规则](https://help.steampowered.com/en/faqs/view/2B3F-DAEF-846B-A0E8)和 [Steamworks 定价概览](https://partner.steamgames.com/doc/store/pricing)。
   - **Google Play 和 YouTube**：[Google Play 国家/地区规则](https://support.google.com/googleplay/answer/7431675)和 [YouTube 会员各地区价格](https://support.google.com/youtube/answer/6306576)。
3. 在其他商店里，先在网页底部找一找国家或货币选择器，再考虑要不要开 VPN 或代理。
4. 如果某家公开商店仍按 IP 隐藏价格，而您想同时对比多个国家，请使用 Proxy Workbench 中的[从多个国家查看同一网页](../proxies/page-from-countries.md)。
5. 把标价当成参考前，请先看清结账规则：标价可能不含税费、运费或银行换汇手续费，而且数字商店通常要求当地付款方式，并限制更改国家的频率。

## 如果还是不行

- **页面总是跳回您所在的国家。** 清除 Cookie，或在不登录的情况下使用无痕窗口打开。
- **“从多个国家查看同一网页”没有显示价格。** 它只读取初始 HTML，不运行脚本；请在浏览器中打开该页面，或查看 [region-run](../proxies/region-report.md)。
- **商店拒绝按其他国家的价格付款。** 能看到公开价格不代表可以在那里购买；请遵守商店本身的地区与支付规则。

没有成功？请询问 AI，或在 [Telegram](https://t.me/david1799) 或 [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) 上联系项目。
