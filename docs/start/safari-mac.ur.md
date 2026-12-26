---
layout: guide
lang: ur
title: "Mac پر Proxy Workbench کے ذریعے Safari استعمال کریں"
description: "براؤزر ایکسٹینشن کے بغیر macOS کی سسٹم پراکسی ترتیبات کے ذریعے Safari کو Proxy Workbench سے گزاریں۔"
entrance: open
order: 41
---

# Mac پر Proxy Workbench کے ذریعے Safari استعمال کریں

[English](safari-mac.md)

آپ Mac پر Safari استعمال کرتے ہیں اور اسے Proxy Workbench سے گزارنا چاہتے ہیں، کیونکہ ہماری براؤزر ایکسٹینشن Safari کے بجائے Chrome اور Firefox میں کام کرتی ہے۔

کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔

1. اپنے Mac پر Proxy Workbench کھولیں، بائیں طرف **Internet** (انٹرنیٹ) منتخب کریں اور **Connect** (کنیکٹ کریں) دبائیں۔
2. **You are connected** (آپ کنیکٹ ہو گئے ہیں) یا **On, without a server** (سرور کے بغیر چالو) آنے کا انتظار کریں۔ پہلے سے سیٹ **Browser and most programs** (براؤزر اور زیادہ تر پروگرام) موڈ میں Proxy Workbench آپ کی فعال macOS نیٹ ورک سروس پر HTTP اور HTTPS پراکسی سیٹ کرتا ہے، اور Safari اسے خود استعمال کرتا ہے ([Apple پراکسی ترتیبات](https://support.apple.com/guide/mac-help/mchlp2591/mac))۔
3. اگر macOS نیٹ ورک پراکسی ترتیبات بدلنے کے لیے ایڈمنسٹریٹر پاس ورڈ مانگے تو سسٹم ونڈو میں اس کی تصدیق کر دیں۔
4. Safari کھولیں اور دیکھیں کہ ویب سائٹس کون سا پتہ دیکھ رہی ہیں ([رفتار اور پتہ جانچیں](check-connection.ur.md))۔ جب ایپ **On, without a server** (سرور کے بغیر چالو) دکھائے تو ویب سائٹس اب بھی آپ کا اپنا پتہ دیکھتی ہیں۔
5. کام ختم ہونے پر ایپ میں یا گھڑی کے پاس Mac مینو بار سے **Disconnect** (منقطع کریں) دبائیں۔ Proxy Workbench پچھلی macOS پراکسی ترتیبات واپس کر دیتا ہے۔

اجنبیوں کے مفت سروروں کے ذریعے پاس ورڈ نہ لکھیں اور بینکنگ نہ کھولیں ([یہ کتنا محفوظ ہے؟](is-it-safe.ur.md))۔

## اگر کام نہ کرے

- **Safari پراکسی نظر انداز کرتا ہے یا آپ کا پرانا ملک دکھاتا ہے۔** **System Settings → Apple Account → iCloud → Private Relay** میں [iCloud Private Relay](https://support.apple.com/en-us/102602) دیکھیں اور Proxy Workbench استعمال کرتے وقت اسے عارضی طور پر روک دیں، یا [**Entire computer** (پورا کمپیوٹر)](whole-computer.ur.md) آن کریں۔
- **آپ دیکھنا چاہتے ہیں کہ macOS نے کیا لاگو کیا ہے۔** Safari میں **Safari → Settings → Advanced → Proxies → Change Settings** کھولیں ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac))۔
- **کوئی اور VPN پہلے سے آن ہے۔** اسے بند کریں یا [براؤزنگ کے دوران دوسرا VPN آن رکھیں](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) دیکھیں۔
- **کریش کے بعد انٹرنیٹ نہیں چل رہا۔** Proxy Workbench دوبارہ کھولیں تاکہ وہ ترتیبات واپس کر دے، یا [VPN کے بعد انٹرنیٹ ٹھیک کریں](fix-internet.ur.md) دیکھیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
