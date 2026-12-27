---
layout: guide
lang: ur
title: "رجسٹریشن کے بغیر Linux کے لیے مفت VPN"
description: "AppImage، ایک کمانڈ انسٹال یا CLI کے ذریعے Linux پر Proxy Workbench چلائیں، فی ایپ اصولوں اور بغیر اسکرین سرور سپورٹ کے ساتھ۔"
entrance: open
order: 64
---

# رجسٹریشن کے بغیر Linux کے لیے مفت VPN

[English](free-vpn-linux.md)

Proxy Workbench اکاؤنٹ اور اشتہارات کے بغیر Linux ڈیسک ٹاپس اور سرورز کے لیے ایک مفت، اوپن سورس VPN (AGPL-3.0-only) ہے۔ اپنے براؤزر، کسی ایک پروگرام یا پوری مشین کو گزارنے کے لیے AppImage، ایک کمانڈ انسٹالر یا ٹرمینل CLI استعمال کریں۔

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ur.html">Proxy Workbench ڈاؤن لوڈ کریں</a></p>

## Linux پر انسٹال اور کنیکٹ کرنے کا طریقہ

کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔

1. [ڈاؤن لوڈ صفحے](https://proxyworkbench.com/download.ur.html) سے Linux AppImage ڈاؤن لوڈ کریں اور `sha256sum 'FILE'` سے اس کی تصدیق کریں۔ یا ایک کمانڈ سے انسٹال کریں: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([تفصیلات](connect.ur.md#one-command))۔
2. اگر AppImage براہ راست استعمال کر رہے ہیں تو `chmod u+x 'FILE'` چلائیں اور اسے شروع کریں۔ ایپ آپ کے براؤزر میں کھلے گی۔
3. بائیں طرف **Internet** (انٹرنیٹ) منتخب کریں اور **Connect** (کنیکٹ کریں) دبائیں۔
4. مفت سرورز کے بارے میں پہلی بار آنے والا نوٹ پڑھیں اور **Got it, connect** (سمجھ گیا، کنیکٹ کریں)، یا انہیں چھوڑنے کے لیے **Only without other people’s servers** (صرف دوسروں کے سرور کے بغیر) چنیں۔
5. ان ٹرمینل ٹولز اور ایپس کے لیے جو سسٹم پراکسی کو نظر انداز کرتی ہیں، [**Entire computer** (پورا کمپیوٹر)](whole-computer.ur.md) آن کریں اور `polkit`/`pkexec` پیغام کی تصدیق کریں۔

مفت سرور اجنبی لوگ چلاتے ہیں: ان پر پاس ورڈ، بینکنگ اور کام کی کلیدیں استعمال کرنے سے بچیں ([یہ کتنا محفوظ ہے؟](is-it-safe.ur.md))۔ اگر آپ WireGuard کی ڈیسک ٹاپ ونڈو پسند کرتے ہیں تو [ونڈو کے ساتھ Linux پر WireGuard](wireguard-linux-window.ur.md) دیکھیں۔

## کیا یہ بغیر اسکرین والے Linux سرور پر کام کرتا ہے؟

جی ہاں۔ کرنل 5.12 یا نئے ورژن پر `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` پورے سرور کو آپ کے پتے سے گزارتا ہے اور SSH پورٹ کو قابل رسائی رکھتا ہے۔ مکمل مراحل اور `systemd` سیٹ اپ: [پورے Linux کو ایک پتے سے بھیجیں](linux-whole-system.ur.md)۔

## کیا میں صرف ایک Linux پروگرام کو VPN سے گزار سکتا ہوں؟

جی ہاں۔ ڈیسک ٹاپ ایپ میں **Choose which sites go through the connection → Programs** (منتخب کریں کون سی ویب سائٹس کنکشن سے گزریں ← پروگرام) کے نیچے **Only these programs through the VPN** (صرف یہ پروگرام VPN کے ذریعے) چنیں اور **Entire computer** (پورا کمپیوٹر) چالو کریں۔ ٹرمینل میں `--device --only-app /path/to/program` دیں ([تفصیلات](whole-computer.ur.md#صرف-کچھ-پروگرام))۔

## میں Proxy Workbench کو صاف طریقے سے کیسے ہٹاؤں؟

اپنے سسٹم پراکسی کی ترتیبات بحال ہونے کے بعد، اپنا ڈیٹا محفوظ رکھتے ہوئے ایپ ہٹانے کے لیے `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` چلائیں۔ اگر کسی دستی صفائی کی ضرورت ہو تو [ایپ ہٹائیں](remove-the-app.ur.md) دیکھیں۔

## اگر کام نہ کرے

- **Entire computer (پورا کمپیوٹر) سوئچ چھپا ہوا ہے۔** `polkit` (کچھ ڈسٹری بیوشنز پر `pkexec`) انسٹال کریں اور ایپ دوبارہ شروع کریں۔
- **کوئی اور VPN (WireGuard، Tailscale) چالو ہے۔** `--device` اسے اوور رائٹ کرنے سے انکار کرتا ہے؛ پہلے اسے منقطع کریں یا صرف براؤزر موڈ استعمال کریں۔
- **AppImage شروع نہیں ہوتی۔** `chmod u+x 'FILE'` چیک کریں اور دیکھیں کہ آپ کا سسٹم FUSE سپورٹ کرتا ہے یا نہیں، یا ٹرمینل CLI آزمائیں۔
- **مفت سرور اکثر بند ہو جاتے ہیں۔** روزمرہ سرورز یا کام کی مشینوں کے لیے [آپ کا اپنا سرور](own-server.ur.md) زیادہ مستحکم ہے۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کو لکھیں۔
