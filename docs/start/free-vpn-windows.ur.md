---
layout: guide
lang: ur
title: "رجسٹریشن کے بغیر Windows کے لیے مفت VPN"
description: "اکاؤنٹ یا اشتہارات کے بغیر Windows 10 یا 11 پر Proxy Workbench انسٹال کریں، فائل جانچیں، اور ایک بٹن سے کنیکٹ کریں۔"
entrance: open
order: 61
---

# رجسٹریشن کے بغیر Windows کے لیے مفت VPN

[English](free-vpn-windows.md)

Proxy Workbench اکاؤنٹ، اشتہارات اور دستاویزات کے بغیر Windows 10 اور 11 (64 بٹ) کے لیے ایک مفت، اوپن سورس VPN ہے۔ **Connect** (کنیکٹ کریں) دبائیں، اور ایپ آپ کے براؤزر کی ترتیبات کو آسانی سے بحال ہونے کے قابل رکھتے ہوئے کوئی چلتا سرور یا پراکسی تلاش کرتی ہے۔

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ur.html">Proxy Workbench ڈاؤن لوڈ کریں</a></p>

## Windows پر کنیکٹ کرنے کا طریقہ

کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔

1. [ڈاؤن لوڈ صفحے](https://proxyworkbench.com/download.ur.html) سے Windows انسٹالر (یا پورٹ ایبل آرکائیو) ڈاؤن لوڈ کریں اور کھولنے سے پہلے اس کا SHA-256 چیک سم ملائیں۔ آپ PowerShell بھی استعمال کر سکتے ہیں: `irm https://proxyworkbench.com/install.ps1 | iex` ([ایک کمانڈ کی تفصیلات](connect.ur.md#one-command))۔
2. فائل چلائیں۔ اگر Windows “Windows protected your PC” دکھائے تو **More info** اور **Run anyway** پر کلک کریں ([یہ کیوں تنبیہ دیتا ہے](../program/download-warnings.md#if-your-system-warns-about-a-download))۔
3. Proxy Workbench کھولیں، بائیں طرف **Internet** (انٹرنیٹ) منتخب کریں اور **Connect** (کنیکٹ کریں) دبائیں۔
4. مفت سرورز کے بارے میں پہلی بار آنے والا نوٹ پڑھیں: اجنبی انہیں چلاتے ہیں اور دیکھتے ہیں کہ آپ کون سی ویب سائٹس کھولتے ہیں۔ **Got it, connect** (سمجھ گیا، کنیکٹ کریں)، یا انہیں چھوڑنے کے لیے **Only without other people’s servers** (صرف دوسروں کے سرور کے بغیر) دبائیں۔
5. **You are connected** (آپ کنیکٹ ہو گئے ہیں) یا **On, without a server** (سرور کے بغیر چالو) کا انتظار کریں۔ براؤزر کے باہر ایپس کے لیے [**Entire computer** (پورا کمپیوٹر)](whole-computer.ur.md) آن کریں۔ کام ختم ہونے پر **Disconnect** (منقطع کریں) دبائیں۔

مفت سرور اجنبیوں کے ہوتے ہیں: کھلے صفحات اور ویڈیو کے لیے ٹھیک، مگر پاس ورڈ، بینکنگ یا کام کی دستاویزات کے لیے نہیں ([یہ کتنا محفوظ ہے؟](is-it-safe.ur.md))۔ سورس کوڈ AGPL-3.0-only کے تحت کھلا ہے۔

## Windows SmartScreen انسٹالر کے بارے میں تنبیہ کیوں دیتا ہے؟

Windows بلڈ پر ابھی معاوضہ شدہ ناشر کا دستخط نہیں ہے، اس لیے اصل فائل کے لیے بھی SmartScreen “Unknown publisher” دکھاتا ہے۔ پہلے ڈاؤن لوڈ صفحے پر SHA-256 چیک سم جانچیں، اور کبھی بھی Smart App Control یا اینٹی وائرس تنبیہیں بند نہ کریں۔

## کیا یہ Windows 7 پر یا Smart App Control کے ساتھ کام کرتا ہے؟

Proxy Workbench، Windows 7 پر نہیں چلتا؛ پرانا PC اس کے بجائے اسی گھریلو نیٹ ورک پر کسی نئے کمپیوٹر سے کنکشن ادھار لے سکتا ہے ([Windows 7 گائیڈ](windows-7.ur.md))۔ Smart App Control غیر دستخط شدہ ایپس کو روکتا ہے، اس لیے اسے آن رکھیں اور کوئی دوسرا کمپیوٹر یا [Android فون](phone-android.ur.md) استعمال کریں۔

## کیا میں صرف ایک Windows پروگرام کو VPN سے گزار سکتا ہوں؟

جی ہاں۔ **All ways and settings → Choose which sites go through the connection → Programs** (تمام طریقے اور ترتیبات ← منتخب کریں کون سی ویب سائٹس کنکشن سے گزریں ← پروگرام) کے نیچے **Only these programs through the VPN** (صرف یہ پروگرام VPN کے ذریعے) چنیں، پروگرام شامل کریں اور **Whole computer, every program (VPN)** (پورا کمپیوٹر، ہر پروگرام (VPN)) آن کریں ([تفصیلات](one-program.ur.md))۔

## اگر کام نہ کرے

- **اینٹی وائرس `mihomo-` ہٹا دیتا ہے۔** یہ ایپ کے ساتھ شامل اوپن سورس نیٹ ورک ہیلپر ہے۔ اینٹی وائرس بند کرنے کے بجائے [درست مراحل](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) پر عمل کریں۔
- **صرف براؤزر VPN استعمال کرتا ہے۔** [**Entire computer** (پورا کمپیوٹر)](whole-computer.ur.md) آن کریں اور Windows اجازت ڈائیلاگ کی تصدیق کریں۔
- **کریش کے بعد انٹرنیٹ نہیں چل رہا۔** Proxy Workbench دوبارہ کھولیں تاکہ وہ آپ کی پراکسی ترتیبات بحال کر دے، یا [VPN کے بعد انٹرنیٹ ٹھیک کریں](fix-internet.ur.md) پڑھیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کو لکھیں۔
