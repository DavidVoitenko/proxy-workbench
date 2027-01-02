---
layout: guide
lang: ur
title: "ونڈو کے ساتھ Linux پر WireGuard"
description: "Linux پر Proxy Workbench ونڈو میں اپنی WireGuard یا AmneziaWG .conf فائل کنیکٹ کریں۔"
entrance: expert
order: 37
---

# ونڈو کے ساتھ Linux پر WireGuard

[English](wireguard-linux-window.md)

آپ کے پاس Linux پر WireGuard `.conf` فائل ہے اور آپ خود سے `wg-quick` چلانے کے بجائے Proxy Workbench ونڈو سے کنیکٹ کرنا چاہتے ہیں۔

Proxy Workbench پہلے ہی Linux پر `.conf` فائل استعمال کرنے کے دو طریقے سپورٹ کرتا ہے: اسے **انٹرنیٹ** ونڈو میں پیسٹ کرنا (WireGuard اور AmneziaWG دونوں کے لیے)، یا NetworkManager میں عارضی پروفائل رجسٹر کرنا۔

1. Linux پر Proxy Workbench کھولیں اور بائیں طرف **انٹرنیٹ** منتخب کریں۔ ایپ ابھی نہیں ہے؟ [ڈاؤن لوڈ کریں](https://proxyworkbench.com/download.ur.html) اور [محفوظ طریقے سے کھولیں](../program/download-warnings.md#if-your-system-warns-about-a-download)۔
2. اپنی `.conf` فائل کسی ٹیکسٹ ایڈیٹر میں کھولیں اور سارا متن کاپی کر لیں (`[Interface]` اور `[Peer]` دونوں)۔ اگر آپ فائل کو ایک بار ٹرمینل سے پڑھوانا چاہیں تو `proxy-workbench unblock add --file tunnel.conf` چلائیں اور مرحلہ 3 چھوڑ دیں۔
3. **میرے پاس اپنا پراکسی ہے** دبائیں، متن کو خانے میں پیسٹ کریں اور **جانچیں اور کنیکٹ کریں** دبائیں۔
4. **آپ کنیکٹ ہیں** آنے کا انتظار کریں۔ براؤزر سے باہر کی ایپس کو بھی WireGuard سے گزارنے کے لیے **تمام طریقے اور ترتیبات** کھولیں اور **پورا کمپیوٹر** آن کریں ([چنیں کہ کیا VPN سے گزرے](whole-computer.ur.md) دیکھیں)۔
5. جب عام انٹرنیٹ واپس چاہئیں تو **منقطع کریں** دبائیں۔

## اصل NetworkManager موڈ (کلیدیں پیسٹ کیے بغیر)

اگر آپ چاہتے ہیں کہ Linux NetworkManager کسی ٹیکسٹ باکس میں کلیدیں پیسٹ کیے بغیر ٹنل سنبھالے، تو Desktop کو `PROXY_WORKBENCH_HOST_VPN=1` کے ساتھ شروع کریں (NetworkManager، `nmcli`، JSON سپورٹ والا `busctl` اور PyGObject درکار ہیں)۔ گیٹ وے تک LAN رسائی بند کریں، **گیٹ وے → عارضی WireGuard** کھولیں، اپنی `.conf` فائل کا پورا پاتھ لکھیں (اجازت `0400` یا `0600`)، پھر **رجسٹریشن دیکھیں → پروفائل رجسٹر کریں** اور **کنکشن کا پیش منظر → VPN کنیکٹ کریں** دبائیں۔ مکمل تقاضے: [WireGuard پروفائل گائیڈ](../vpn/wireguard-profile.md) (روسی میں)۔

## اگر کام نہ کرے

- **متن پہچانا نہیں گیا۔** یقینی بنائیں کہ آپ نے `[Interface]` (`PrivateKey`، `Address`) اور `[Peer]` (`PublicKey`، `Endpoint`) دونوں مکمل کاپی کیے ہیں۔
- **Linux پر پورا کمپیوٹر چھپا ہوا ہے۔** `polkit` (`pkexec`) انسٹال کریں اور Proxy Workbench دوبارہ شروع کریں۔
- **عارضی WireGuard فائل مسترد کرتا ہے۔** `chmod 600 file.conf` چلائیں، LAN گیٹ وے رسائی بند کریں، اور `PreUp`/`PostUp` کمانڈز یا AmneziaWG فیلڈز ہٹا دیں۔ AmneziaWG کے لیے اوپر دیے گئے **انٹرنیٹ** ٹیب والے مراحل استعمال کریں۔
- **کلیدیں نجی رکھنا ضروری ہے۔** اپنی `.conf` فائل یا اس کی کلیدیں کبھی چیٹ یا عوامی رپورٹس میں نہ بھیجیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
