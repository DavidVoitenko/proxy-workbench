---
layout: guide
lang: ur
title: "Proxy Workbench کے ذریعے Spotify"
description: "کمپیوٹر پر Spotify میں مقامی پراکسی پتہ درج کریں، یا Android پر Spotify کنیکٹ کریں۔"
entrance: open
order: 25
---

# Proxy Workbench کے ذریعے Spotify

[English](spotify.md)

آپ کے نیٹ ورک پر Spotify نہیں کھلتا، یا آپ صرف Spotify کی ڈیسک ٹاپ ایپ کو Proxy Workbench کے ذریعے چلانا چاہتے ہیں۔

## کمپیوٹر پر

کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔

1. Proxy Workbench کھولیں اور بائیں طرف **Internet** (انٹرنیٹ) منتخب کریں۔ ایپ ابھی نہیں ہے؟ [ڈاؤن لوڈ کریں](https://proxyworkbench.com/download.ur.html) اور [محفوظ طریقے سے کھولیں](../program/download-warnings.md#if-your-system-warns-about-a-download)۔
2. **All ways and settings** (تمام طریقے اور ترتیبات) دبائیں، پھر **Choose which sites go through the connection** (چنیں کہ کون سی ویب سائٹس کنکشن سے گزریں)۔
3. **Only programs that I set up myself** (صرف وہ پروگرام جو میں خود سیٹ کروں) منتخب کریں اور **Save** (محفوظ کریں) دبائیں (یا اگر دوسری ایپس کو بھی ضرورت ہو تو عام VPN موڈ آن رہنے دیں، دیکھیں [ایک پروگرام VPN کے ذریعے](one-program.ur.md))۔
4. ضرورت ہو تو **Country** (ملک) چنیں۔ **Connect** (کنیکٹ کریں) دبائیں۔ باقی ایپس اپنا معمول کا کنکشن رکھتی ہیں اور آپ کا اصل پتہ دکھا سکتی ہیں۔
5. **Details** (تفصیل) کھولیں اور **Local address** (مقامی پتہ: `127.0.0.1` اور پورٹ نمبر) کاپی کریں۔
6. Spotify کی ڈیسک ٹاپ ایپ میں اپنا پروفائل مینو → Settings کھولیں، Proxy settings تک نیچے جائیں، HTTP یا SOCKS5 چنیں، `127.0.0.1` اور وہ پورٹ درج کریں، اور Spotify دوبارہ شروع کریں۔

## Android فون پر

Android پر Spotify میں پراکسی کا خانہ نہیں ہوتا۔ [Workbench VPN](phone-android.ur.md) کھولیں، **ملک** میں کوئی موزوں ملک چنیں، اور **کنیکٹ کریں** پر ٹیپ کریں۔

## Spotify کے قواعد کیا کہتے ہیں

[Spotify Abuse Detection](https://support.spotify.com/us/article/abuse-detection/) کے مطابق VPN یا پراکسی سے حفاظتی ایرر آ سکتا ہے اور صارفین سے انہیں بند کرنے کو کہا جاتا ہے۔ آپ کے اکاؤنٹ کا ملک اس جگہ سے جڑا ہوتا ہے جہاں آپ نے اکاؤنٹ بنایا اور ادائیگی کے طریقے سے ([Spotify Country or region settings](https://support.spotify.com/us/article/country-region-settings/))۔ مفت عوامی سروروں کے ذریعے اپنا Spotify پاس ورڈ یا ادائیگی کا کارڈ درج نہ کریں ([یہ کتنا محفوظ ہے؟](is-it-safe.ur.md))۔

## اگر کام نہ کرے

- Spotify کہتا ہے کہ درخواست پوری نہیں ہو سکتی۔ اگر مشترکہ پتہ بلاک کر دیا گیا ہو تو **Another server** (دوسرا سرور) دبائیں یا [اپنی پراکسی](own-proxy.ur.md) آزمائیں۔
- Proxy کا حصہ نہیں ملتا یا کام نہیں کرتا۔ Spotify کی پراکسی واپس No Proxy یا Auto-detect پر کریں، پھر Proxy Workbench کو واپس **Everything** (سب کچھ) پر کریں اور **Entire computer** (پورا کمپیوٹر) آن کریں ([منتخب کریں کہ VPN سے کیا گزرے](whole-computer.ur.md))۔
- Proxy Workbench بند کرنے کے بعد Spotify کام نہیں کرتا۔ جب ایپ نہ چل رہی ہو تو Spotify کی پراکسی ترتیب واپس Auto-detect یا No Proxy پر کر دیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کو لکھیں۔
