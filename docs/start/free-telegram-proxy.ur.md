---
layout: guide
lang: ur
title: "Telegram کے لیے چلتا ہوا مفت پراکسی"
description: "اجنبیوں کے سرور کے بغیر کمپیوٹر پر لوکل برج، ہر 3 گھنٹے بعد جانچے گئے تازہ مفت SOCKS5 پراکسی، یا ایک بٹن والے VPN سے Telegram چلائیں۔"
entrance: open
order: 7.5
---

# Telegram کے لیے چلتا ہوا مفت پراکسی

[English](free-telegram-proxy.md)

Proxy Workbench میں آپ کے پاس تین طریقے ہیں: تیسرے فریق کے سرور کے بغیر کمپیوٹر پر لوکل برج، [سرورز کے صفحے](https://proxyworkbench.com/servers.ur.html#links-proxies) یا ایپ سے جانچے گئے مفت SOCKS5 پراکسی، یا ایک بٹن والا مکمل VPN۔

**آپ کو یہ بٹن چاہیے: Turn on for Telegram (Telegram کے لیے چالو کریں)**

## 1. کمپیوٹر پر لوکل برج (تیسرے فریق کے سرور کے بغیر)

کمپیوٹر پر پیغامات کے لیے بہترین، تاکہ آپ کا ٹریفک اجنبیوں کے ذریعے نہ جائے:

کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔

1. Proxy Workbench کھولیں اور **Internet** (انٹرنیٹ) منتخب کریں۔
2. **All ways and settings → Free ways: without a server, Telegram → Telegram** (تمام طریقے اور ترتیبات ← مفت طریقے: سرور کے بغیر، Telegram ← Telegram) کھولیں۔
3. **Turn on for Telegram** (Telegram کے لیے چالو کریں) دبائیں، پھر **Open in Telegram** (Telegram میں کھولیں) دبائیں۔
4. Telegram میں **Connect Proxy** (پراکسی کنیکٹ کریں) (`127.0.0.1`) دبائیں۔ چیٹ کے دوران Proxy Workbench کھلا رکھیں۔

مکمل مراحل اور بعد میں بند کرنے کا طریقہ: [Telegram کو واپس چلائیں](telegram.ur.md)۔

## 2. جانچے گئے مفت SOCKS5 پراکسی

- **تازہ صفحے سے:** [servers.ur.html](https://proxyworkbench.com/servers.ur.html#links-proxies) کھولیں اور `proxies/socks5.txt` کاپی کریں (GitHub جانچوں سے ہر 3 گھنٹے بعد اپ ڈیٹ ہوتا ہے؛ اگر GitHub نہ کھلے تو **mirror** (متبادل) لنک استعمال کریں)۔ ایک پتہ Telegram کی پراکسی ترتیبات میں چسپاں کریں۔
- **کمپیوٹر ایپ میں:** **Check → More settings** (جانچ ← مزید ترتیبات) منتخب کریں، **What do you need?** (آپ کو کیا چاہیے؟) کے تحت **Telegram web page** (Telegram ویب صفحہ) چنیں، اور **Find** (تلاش کریں) دبائیں۔ چلتے ہوئے پتوں کی فہرست کے لیے **Copy** (کاپی کریں) دبائیں، یا **Gateway** (گیٹ وے) (`127.0.0.1:8899`) چالو کر کے **Open in Telegram Desktop** (Telegram Desktop میں کھولیں) دبائیں۔ دیکھیں [مفت پراکسی تلاش کریں](find-free-proxies.ur.md) اور [میری ایپ کے لیے ایک پتہ](one-address.ur.md)۔
- **Android فون پر:** **Workbench VPN** میں **مزید → مفت پراکسی → پراکسی تلاش کریں** کھولیں، **SOCKS5** کے حساب سے چھانٹیں، ایک پتہ کاپی کریں اور اسے Telegram کی پراکسی ترتیبات میں چسپاں کریں۔

## Telegram کے مفت پراکسی کے بارے میں سچ بات

- **آواز اور ویڈیو کالز:** **Telegram web page** کی جانچ صرف عوامی ویب صفحہ جانچتی ہے، کالز نہیں۔ زیادہ تر مفت SOCKS5 پراکسی اور لوکل گیٹ وے UDP نہیں چلاتے۔ کالز کے لیے ایک بٹن سے کنیکٹ کریں اور [**Entire computer** (پورا کمپیوٹر)](whole-computer.ur.md) چالو کریں (یا Android پر **Workbench VPN** میں ایسا سرور استعمال کریں جو UDP گزارے)۔
- **مختصر عمر:** مفت پراکسی جلدی بند ہو جاتے ہیں۔ استعمال سے فوراً پہلے انہیں دوبارہ جانچیں۔
- **حفاظت:** مفت پراکسی اجنبی لوگ چلاتے ہیں۔ Proxy Workbench آپ سے کبھی بھی Telegram لاگ ان کوڈ یا پاس ورڈ نہیں مانگتی ([Telegram کے عمومی سوالات](https://telegram.org/faq))۔ Telegram آپ کے پیغامات معمول کے مطابق خود انکرپٹ کرتی ہے۔
- **آپ کے اپنے پراکسی:** اگر آپ کے پاس اپنی SOCKS5 یا MTProto فہرست ہے تو دیکھیں [ذاتی SOCKS5 اور MTProto ترتیبات منتقل کریں](../gateway/telegram-profile.md)۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
