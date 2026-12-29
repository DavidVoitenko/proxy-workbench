---
layout: guide
lang: ur
title: "رجسٹریشن کے بغیر Mac کے لیے مفت VPN"
description: "اکاؤنٹ یا اشتہارات کے بغیر macOS (Apple Silicon اور Intel) پر Proxy Workbench استعمال کریں، Safari اور پورے Mac موڈ سمیت۔"
entrance: open
order: 62
---

# رجسٹریشن کے بغیر Mac کے لیے مفت VPN

[English](free-vpn-mac.md)

Proxy Workbench اکاؤنٹ، اشتہارات اور رجسٹریشن کے بغیر macOS (Apple Silicon اور Intel) کے لیے ایک مفت، اوپن سورس VPN ہے۔ پہلے سے یہ macOS کا سسٹم پراکسی سیٹ کرتا ہے تاکہ Safari اور دوسرے براؤزر فوراً کام کریں، اور منقطع کرنے پر آپ کی ترتیبات بحال کر دیتا ہے۔

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ur.html">Proxy Workbench ڈاؤن لوڈ کریں</a></p>

## Mac پر کنیکٹ کرنے کا طریقہ

کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔

1. [ڈاؤن لوڈ صفحے](https://proxyworkbench.com/download.ur.html) سے اپنے Mac کے لیے `.dmg` فائل ڈاؤن لوڈ کریں (یا ٹرمینل سے انسٹال کریں: `curl -fsSL https://proxyworkbench.com/install.sh | sh`) اور پہلے اس کا SHA-256 چیک سم جانچیں۔
2. ڈسک امیج کھولیں اور Proxy Workbench کو **Applications** میں کھینچ کر ڈالیں۔
3. ایپ شروع کریں۔ اگر macOS کہے کہ وہ ایپ کی تصدیق نہیں کر سکا تو **Done** پر کلک کریں، **System Settings → Privacy & Security → Security** کھولیں اور **Open Anyway** پر کلک کریں ([تفصیلات](../program/download-warnings.md#if-your-system-warns-about-a-download))۔
4. بائیں طرف **Internet** (انٹرنیٹ) چنیں اور **Connect** (کنیکٹ کریں) دبائیں۔ اگر سسٹم پراکسی ترتیبات بدلنے کے لیے پوچھے تو اپنا macOS ایڈمنسٹریٹر پاس ورڈ درج کریں۔
5. **You are connected** (آپ کنیکٹ ہو گئے ہیں) یا **On, without a server** (سرور کے بغیر چالو) کا انتظار کریں۔ ایپ سے یا گھڑی کے پاس مینو بار آئیکن سے منقطع کریں۔

مفت سرور اجنبی لوگ چلاتے ہیں: ان کے ذریعے آن لائن بینکنگ، پاس ورڈ یا کام کی دستاویزات نہ کھولیں ([یہ کتنا محفوظ ہے؟](is-it-safe.ur.md))۔ ان پروگراموں کے لیے جو سسٹم پراکسی کو نظر انداز کرتے ہیں، [**Entire computer** (پورا کمپیوٹر)](whole-computer.ur.md) آن کریں۔

## macOS یہ کیوں کہتا ہے کہ وہ ایپ کی تصدیق نہیں کر سکا؟

Mac بلڈ پر ابھی معاوضہ شدہ Apple Developer دستخط نہیں ہے، اس لیے اصل فائلوں کے لیے بھی Gatekeeper تنبیہ دیتا ہے۔ اس پیغام کا مطلب مالویئر ملنا نہیں ہے۔ **Open Anyway** استعمال کرنے سے پہلے ڈاؤن لوڈ صفحے پر SHA-256 چیک سم جانچ لیں۔

## کیا یہ Safari کے ساتھ کام کرتا ہے؟

جی ہاں۔ پہلے سے سیٹ **Browser and most programs** (براؤزر اور زیادہ تر پروگرام) موڈ میں Proxy Workbench macOS کی HTTP اور HTTPS پراکسی ترتیبات اپ ڈیٹ کرتا ہے، اس لیے Safari کسی براؤزر ایکسٹینشن کے بغیر یہ کنکشن استعمال کرتا ہے ([Mac پر Safari گائیڈ](safari-mac.ur.md))۔

## کیا میں Mac پر الگ ایپس کو VPN سے گزارنے کے لیے چن سکتا ہوں؟

نہیں۔ macOS قابل اعتماد طریقے سے ایپ کو نہیں بتاتا کہ کس پروگرام نے کنکشن کھولا، اس لیے Mac پر فی ایپ فہرست چھپی رہتی ہے۔ اس کے بجائے **Choose which sites go through the connection** (منتخب کریں کون سی ویب سائٹس کنکشن سے گزریں) کے نیچے **Everything except** (ان کے سوا سب کچھ) یا **Only sites from my list** (صرف میری فہرست کی ویب سائٹس) استعمال کریں ([تفصیلات](whole-computer.ur.md#صرف-کچھ-ویب-سائٹس))۔

## اگر کام نہ کرے

- **Safari اب بھی آپ کا پرانا ملک دکھاتا ہے۔** macOS ترتیبات میں iCloud Private Relay روک دیں یا [**Entire computer** (پورا کمپیوٹر)](whole-computer.ur.md) آن کریں ([Safari گائیڈ](safari-mac.ur.md))۔
- **Open Anyway بٹن نظر نہیں آ رہا۔** پہلے ایپ کو ایک بار چلائیں تاکہ macOS کوشش درج کر لے؛ بٹن تقریباً ایک گھنٹے تک دکھائی دیتا ہے۔
- **Done بٹن موجود نہیں۔** آپ کے پاس macOS 14 یا اس سے پرانا ورژن ہے۔ **Cancel** پر کلک کریں، **Applications** میں Control دبائے رکھ کر ایپ پر کلک کریں، **Open** اور پھر دوبارہ **Open** چنیں۔
- **کوئی اور VPN چالو ہے۔** پہلے دوسرا VPN منقطع کریں، یا [کنیکٹ ہے، مگر کچھ نہیں کھلتا](connected-but-nothing-opens.ur.md) دیکھیں۔
- **کریش کے بعد انٹرنیٹ نہیں چل رہا۔** پراکسی ترتیبات بحال کرنے کے لیے Proxy Workbench دوبارہ کھولیں، یا [VPN کے بعد انٹرنیٹ ٹھیک کریں](fix-internet.ur.md) پر عمل کریں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کو لکھیں۔
