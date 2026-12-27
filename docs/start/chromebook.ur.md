---
layout: guide
lang: ur
title: "Chromebook پر VPN: پراکسی یا Android ایپ"
description: "Chromebook کو فون یا کمپیوٹر کے پراکسی سے کنیکٹ کریں، یا ذاتی ڈیوائس پر Linux اور ADB کے ذریعے Workbench VPN انسٹال کریں۔"
entrance: open
order: 3.6
---

# Chromebook پر VPN: پراکسی یا Android ایپ

[English](chromebook.md)

آپ Chromebook پر VPN چاہتے ہیں، مگر ChromeOS Android فون کی طرح صرف ٹیپ کر کے `.apk` فائلیں انسٹال نہیں کرتا۔

## سب سے آسان طریقہ: فون یا کمپیوٹر سے پراکسی

کسی Linux یا ڈیولپر ترتیب کی ضرورت نہیں ([ChromeOS Wi-Fi ترتیبات](https://support.google.com/chromebook/answer/1047420)):

1. اسی Wi-Fi (گیسٹ نیٹ ورک نہیں) پر کسی [Android فون](share-from-phone.ur.md) یا [کمپیوٹر](tv-console-router.ur.md) سے شیئرنگ شروع کریں۔
2. Chromebook پر نیچے دائیں جانب وقت پر کلک کریں ← Settings ← Network ← Wi-Fi ← اپنے نیٹ ورک کا نام۔
3. Proxy کھولیں، Manual proxy configuration چنیں اور Use the same proxy for all protocols چالو کریں (یا اگر پیش کیا جائے تو `/proxy.pac` لنک چسپاں کریں)۔
4. Android فون یا کمپیوٹر پر دکھایا گیا **پتہ** اور **پورٹ** درج کریں، لاگ اِن اور پاس ورڈ خالی چھوڑ دیں۔
5. کوئی ویب سائٹ کھولیں اور Android فون یا کمپیوٹر پر **ہاں، اجازت دیں** ٹیپ کریں۔

کام مکمل ہونے پر Proxy کو واپس Direct internet connection پر سیٹ کریں، ورنہ Chromebook کا انٹرنیٹ بند ہو جائے گا۔ صرف وہی ایپس جو پراکسی استعمال کرتی ہیں، ٹریفک اس سے گزاریں گی۔

## Linux اور ADB کے ذریعے Android ایپ انسٹال کریں

ایسے ذاتی (غیر منظم) Chromebook پر جو [Android ایپس](https://support.google.com/chromebook/answer/7021273) اور [Linux](https://support.google.com/chromebook/answer/9145439) کو سپورٹ کرتا ہو، آپ [ADB debugging](https://chromeos.dev/en/android-environment/deploying-apps) کے ذریعے Workbench VPN انسٹال کر سکتے ہیں:

ADB چالو کرنے سے پہلے مقامی فائلوں کا بیک اپ لے لیں۔ بعد میں اسے بند کرنے پر فیکٹری ری سیٹ (Powerwash) کی ضرورت پڑ سکتی ہے۔

1. Settings ← Developers ← Linux development environment کھولیں اور Turn on منتخب کریں۔
2. Linux development environment کے نیچے Develop Android apps کھولیں اور ADB debugging چالو کریں۔ Chromebook دوبارہ اسٹارٹ ہوگا۔
3. [ڈاؤن لوڈ صفحے](https://proxyworkbench.com/download.ur.html#android) سے `.apk` ڈاؤن لوڈ کریں: Intel/AMD Chromebook کے لیے `x86-64`، یا ARM Chromebook کے لیے `ARM64` لیں۔ اسے Linux files میں محفوظ کریں۔
4. Linux ٹرمینل میں ضرورت ہو تو `adb` پیکیج انسٹال کریں۔ `adb connect arc` چلائیں، پرامپٹ کی تصدیق کریں اور `adb install filename.apk` چلائیں۔
5. لانچر سے Workbench VPN کھولیں، **شروع کریں** اور **کنیکٹ کریں** پر ٹیپ کریں۔

اسکول یا دفتر کے Chromebook اکثر پراکسی تبدیلیوں اور ADB دونوں کو روک دیتے ہیں۔

## کام نہ کرے تو

- ADB کا آپشن غائب یا دھندلا ہے۔ اسکول یا دفتر کے منظم Chromebook مقامی ADB بند رکھتے ہیں۔ اگر اجازت ہو تو پراکسی کا طریقہ استعمال کریں، یا [اپنے سرور والا روٹر](home-router.ur.md) استعمال کریں۔
- ایپ انسٹال نہیں ہو رہی۔ یقینی بنائیں کہ فائل پروسیسر سے میل کھاتی ہے (`x86-64` یا `ARM64`)۔
- رازداری کا نوٹ۔ اجنبیوں کے مفت سرور کے ذریعے پاس ورڈ درج نہ کریں اور نہ بینک کھولیں ([یہ کتنا محفوظ ہے؟](is-it-safe.ur.md))۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
