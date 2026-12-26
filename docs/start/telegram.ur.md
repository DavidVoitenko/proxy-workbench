---
layout: guide
lang: ur
title: "Telegram واپس چلائیں"
description: "جب ایپ چل رہی ہو تو سرور اور اکاؤنٹ کے بغیر Telegram پیغامات آن کریں۔"
entrance: open
order: 7
---

# Telegram واپس چلائیں

[English](telegram.md)

کمپیوٹر پر آپ کو کسی سرور کی ضرورت نہیں۔ ایپ `127.0.0.1` پر ایک مقامی ویب پراکسی (MTProto/SOCKS5) شروع کرتی ہے اور Telegram کو TLS WebSocket کے اندر سرکاری ویب پتے (`web.telegram.org`، [Telegram MTProto transports](https://core.telegram.org/mtproto/mtproto-transports)) تک پہنچاتی ہے، بغیر کسی دوسرے کے سرور کے۔ جب بغیر سرور والا طریقہ چالو ہو تو یہ ویب پتے کو اس سے گزارتی ہے، اور اگر VPN کنیکٹ ہونے پر ویب پتے ناکام ہو جائیں تو یہ چلتے ہوئے VPN پر منتقل ہو جاتی ہے۔ آپ کا انٹرنیٹ فراہم کنندہ وہ پتہ دیکھ سکتا ہے۔ Telegram ہمیشہ کی طرح آپ کے پیغامات خود انکرپٹ کرتا ہے۔ یہ طریقہ صرف پیغامات کے لیے ہے۔ کالز کے لیے [ایک بٹن سے کنیکٹ کریں](connect.ur.md) اور [**Entire computer** (پورا کمپیوٹر)](whole-computer.ur.md) آن کریں۔ اگر اس کے بجائے جانچی ہوئی SOCKS5 پراکسی چاہیے تو [Telegram کے لیے چلتی ہوئی مفت پراکسیز](free-telegram-proxy.ur.md) دیکھیں۔

**آپ کو یہ بٹن چاہیے: Turn on for Telegram (Telegram کے لیے آن کریں)**

## کمپیوٹر پر

کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔

1. Proxy Workbench کھولیں اور بائیں طرف **Internet** (انٹرنیٹ) منتخب کریں۔ ایپ ابھی نہیں ہے؟ [ڈاؤن لوڈ کریں](https://proxyworkbench.com/download.ur.html) اور [محفوظ طریقے سے کھولیں](../program/download-warnings.md#if-your-system-warns-about-a-download)۔
2. **All ways and settings** (تمام طریقے اور ترتیبات) دبائیں، پھر **Free ways: without a server, Telegram** (مفت طریقے: سرور کے بغیر، Telegram) اور **Telegram**۔
3. **Turn on for Telegram** (Telegram کے لیے آن کریں) دبائیں۔ جب بٹن بدل کر **Open in Telegram** (Telegram میں کھولیں) بن جائے تو اسے دوبارہ دبائیں۔
4. Telegram ایک چھوٹی ونڈو دکھاتا ہے جس میں `127.0.0.1` پتے والا پراکسی سرور لکھا ہوتا ہے۔ یہ آپ کا اپنا کمپیوٹر ہے۔ **Connect Proxy** دبائیں۔
5. چند سیکنڈ میں آپ کی چیٹس اپ ڈیٹ ہونا شروع ہو جائیں گی۔

<img src="../assets/screenshots/open/telegram-on.webp" alt="Telegram آن ہے اور Open in Telegram بٹن نظر آ رہا ہے" width="440">

**ایک بات جان لیں۔** Proxy Workbench آپ کے Telegram اکاؤنٹ کا کوڈ یا پاس ورڈ کبھی نہیں مانگتی۔

Telegram استعمال کرتے وقت ایپ چلتی رہنے دیں۔ آپ براؤزر میں اس کا صفحہ بند کر سکتے ہیں: یہ تب تک کام کرتی ہے جب تک آپ ایپ بند نہ کریں (Mac پر گھڑی کے پاس مینو سے، Windows پر Start مینو میں **Quit Proxy Workbench** سے)۔ ایپ کے ہر نئے آغاز کے بعد اسے یہاں دوبارہ آن کریں۔ یہ صرف اسی کمپیوٹر کے Telegram کے لیے ہے۔

## Android فون پر

1. [Workbench VPN](phone-android.ur.md) کھولیں اور **کنیکٹ کریں** پر ٹیپ کریں۔
2. **کنیکٹ ہے** آنے کا انتظار کریں اور نیچے والی سطر دیکھیں۔ کیا اس میں کسی ملک کا نام لکھا ہے؟ تو Telegram کسی سرور سے جا رہا ہے۔ اسے کھولیں۔
3. سطر پر **سرور نہیں** لکھا ہے؟ دوسری ویب سائٹس کھل سکتی ہیں، مگر Telegram بند رہ سکتا ہے۔ **ملک** پر ٹیپ کریں، کوئی ملک منتخب کریں اور دوبارہ کنیکٹ کریں: اب ایپ صرف سرور استعمال کرے گی۔

iPhone پر [ان تین طریقوں](phone-iphone.ur.md) میں سے کوئی ایک لیں۔

## جب آپ کو مزید ضرورت نہ ہو

Telegram میں **Settings → Advanced → Connection type** کھولیں اور **Disable proxy** منتخب کریں۔ اگر آپ Proxy Workbench ہٹا کر یہ قدم بھول جائیں تو Telegram اسے ڈھونڈتا رہے گا اور کنیکٹ نہیں ہوگا۔

## اگر کام نہ کرے

- **Telegram مسلسل کنیکٹ ہونے کی کوشش کرتا ہے۔** ایپ میں **Turn off** (بند کریں) دبائیں، پھر دوبارہ **Turn on for Telegram** (Telegram کے لیے آن کریں) اور **Open in Telegram** (Telegram میں کھولیں) دبائیں۔
- **ایپ بند کرنے یا کمپیوٹر ری اسٹارٹ کرنے کے بعد Telegram رک گیا۔** ایپ شروع کریں، وہی جگہ کھولیں اور **Turn on for Telegram** (Telegram کے لیے آن کریں) دوبارہ دبائیں۔ Telegram خود کنیکٹ ہو جائے گا۔ یا اوپر بتائے طریقے سے پراکسی بند کر دیں۔
- **کچھ بھی مدد نہیں کرتا۔** ہو سکتا ہے آپ کا نیٹ ورک Telegram کی ویب سائٹ بھی بلاک کرتا ہو۔ تب [ایک بٹن سے کنیکٹ کریں](connect.ur.md)۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کو لکھیں۔
