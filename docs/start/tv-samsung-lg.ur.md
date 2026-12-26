---
layout: guide
lang: ur
title: "VPN کے ذریعے Samsung اور LG ٹی وی"
description: "ہماری VPN ایپ Tizen یا webOS پر انسٹال نہیں ہوتی۔ ہوم گیٹ وے یا ٹی وی کے پاس رکھا کمپیوٹر یا فون استعمال کریں۔"
entrance: open
order: 20.3
---

# VPN کے ذریعے Samsung اور LG ٹی وی

[English](tv-samsung-lg.md)

Samsung ٹی وی Tizen پر اور LG ٹی وی webOS پر چلتے ہیں۔ ہماری ایپ ان پر انسٹال نہیں ہو سکتی۔ ان کی نیٹ ورک ترتیبات میں آپ پتہ، ماسک، گیٹ وے اور DNS لکھ سکتے ہیں ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/)، [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174))، لیکن ان میں HTTP پراکسی کا مینو نہیں ہوتا، اس لیے ہمارے پروگرام کا پتہ اور پورٹ درج نہیں کیا جا سکتا۔

## ہوم گیٹ وے کے ذریعے

**آپ کو کیا چاہیے:** ایک Linux کمپیوٹر جو ہمیشہ چالو رہے اور کیبل سے روٹر سے جڑا ہو۔ پہلے [گیٹ وے سیٹ اپ کریں](home-gateway.ur.md)؛ یہ ٹی وی کے لیے چار نمبر دکھاتا ہے۔

1. Samsung: Settings → General (یا Connection) → Network → Network Status → IP Settings کھولیں۔ IP setting اور DNS setting کو Enter manually پر سیٹ کریں۔
2. webOS 6 یا اس سے نئے LG پر: All Settings → General → Network کھولیں، تار والا یا Wi-Fi کنکشن چنیں، پھر Edit پر جائیں (Wi-Fi کے لیے: Advanced Wi-Fi Settings)۔ Set Automatically بند کر دیں۔ پرانے ماڈلز میں All Settings → Network یا Connection سے شروع کریں۔
3. گیٹ وے سے ملنے والا IP پتہ، subnet mask، gateway اور DNS لکھ کر کنیکٹ کریں۔
4. واپس جانے کے لیے سب کچھ دوبارہ خودکار (automatic) پر سیٹ کر دیں۔

روٹر میں [IPv6 بھی جانچ لیں](home-gateway.ur.md#ipv6-جانچیں)، ورنہ ٹریفک کا کچھ حصہ VPN کے بغیر جائے گا۔

<a id="through-a-windows-computer"></a>

## Windows کمپیوٹر کے ذریعے

ٹی وی کمپیوٹر کے اپنے Wi-Fi سے جڑ جاتا ہے۔

کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔

1. Proxy Workbench میں **Internet** (انٹرنیٹ) منتخب کریں، **Connect** (کنیکٹ کریں) دبائیں، **All ways and settings** (تمام طریقے اور ترتیبات) کھولیں اور **Entire computer** (پورا کمپیوٹر) آن کریں۔ Windows پوچھے تو **Yes** (ہاں) دبائیں۔
2. Windows میں Settings → Network & internet → Mobile hotspot (ترتیبات → نیٹ ورک اور انٹرنیٹ → موبائل ہاٹ اسپاٹ) کھولیں اور اسے آن کریں۔
3. ٹی وی پر اس Wi-Fi نیٹ ورک سے جڑیں۔

کچھ Windows ورژن عام کنکشن کو VPN کے بغیر شیئر کرتے ہیں۔ اگر ٹی وی پر ابھی بھی آپ کا عام ملک نظر آئے تو گیٹ وے یا [کمپیوٹر سے کیبل](xbox.ur.md#ethernet-cable-from-a-windows-computer) استعمال کریں۔

## کمپیوٹر یا فون کی اسکرین ٹی وی پر دکھائیں

تب ویڈیو آپ کے آلے پر، اس کے VPN کے ذریعے چلے گی اور ٹی وی صرف تصویر دکھائے گا۔

- کمپیوٹر سے HDMI کیبل لگانا سب سے آسان طریقہ ہے۔
- کیبل کے بغیر: Windows سے [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display) دبائیں، Mac سے [اسکرین مررنگ](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac) استعمال کریں، فون سے [Samsung مررنگ](https://www.samsung.com/us/support/answer/ANS10001896/) یا [LG مررنگ](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809) استعمال کریں۔ ہر ماڈل ان سب کو سپورٹ نہیں کرتا۔
- پوری اسکرین مرر کریں۔ ویڈیو کے اندر موجود cast بٹن ٹی وی کو خود VPN کے بغیر ویڈیو لوڈ کرنے پر مجبور کر دیتا ہے۔
- Samsung مشورہ دیتا ہے کہ اگر مررنگ میں VPN ترتیب کی خرابی آئے تو VPN بند کر دیں۔ ایسی صورت میں کیبل استعمال کریں۔ کچھ پیڈ سروسز مررنگ کی اجازت نہیں دیتیں۔

فون کا ہاٹ اسپاٹ مدد نہیں کرتا: ہماری فون ایپ پتہ اور پورٹ سے VPN شیئر کرتی ہے، اور ان ٹی وی میں انہیں لکھنے کی جگہ نہیں ہوتی۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا منصوبے کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
