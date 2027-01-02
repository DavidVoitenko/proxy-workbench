---
layout: guide
lang: ur
title: "Amazon Fire ٹیبلٹ پر VPN"
description: "جانچیں کہ آپ کے Fire ٹیبلٹ پر Fire OS 7 ہے یا پرانا ورژن، پھر Workbench VPN انسٹال کریں یا Wi-Fi پراکسی استعمال کریں۔"
entrance: open
order: 3.7
---

# Amazon Fire ٹیبلٹ پر VPN

[English](amazon-fire-tablet.md)

Amazon Fire ٹیبلٹس میں Google Play شامل نہیں ہوتا، اور پرانے Fire OS ورژن Workbench VPN (Android ایپ) کے لیے بہت پرانے ہیں۔

## اپنا Fire OS ورژن جانچیں

اپنا Fire OS ورژن دیکھنے کے لیے **Settings → Device Options → System Updates** کھولیں ([Amazon کے ٹیبلٹ ماڈلز کی فہرست](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices) دیکھیں):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (Android 11، API 30 پر مبنی) Android ورژن کی شرط پوری کرتا ہے۔ مثالوں میں Fire 7 (12th gen, 2022)، Fire HD 8 (12th gen, 2022 اور 2024)، Fire HD 10 (13th gen, 2023) اور Fire Max 11 (13th gen, 2023) شامل ہیں۔
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (Android 9 پر مبنی) بھی ٹھیک ہے۔
- Fire OS 6 (Android 7.1 پر مبنی) یا پرانا: Workbench VPN کو Android 8 یا نیا ورژن چاہیے اور یہ انسٹال نہیں ہوگی۔ کسی [فون](share-from-phone.ur.md) یا [کمپیوٹر](tv-console-router.ur.md#old-phone) سے Wi-Fi پراکسی، یا [روٹر](home-router.ur.md) استعمال کریں۔

## Fire OS 7+ پر Android ایپ انسٹال کریں

1. ٹیبلٹ پر Silk Browser کھولیں، [ڈاؤن لوڈ صفحے](https://proxyworkbench.com/download.ur.html#android) پر جائیں اور `ARM64` `.apk` فائل ڈاؤن لوڈ کریں۔ اگر یہ انسٹال نہ ہو تو `ARMv7` آزمائیں۔
2. **Settings → Security & Privacy → Apps from Unknown Sources** (یا Install unknown apps) کھولیں۔
3. Silk Browser (یا وہ Files ایپ جس سے آپ `.apk` کھولیں گے) کو ایپس انسٹال کرنے کی اجازت دیں۔
4. ڈاؤن لوڈ کی ہوئی `.apk` کھولیں اور **Install** پر ٹیپ کریں۔
5. مرحلہ 2 والی اسی ترتیب پر واپس جائیں اور اجازت دوبارہ بند کر دیں۔
6. Workbench VPN کھولیں، **شروع کریں**، پھر **کنیکٹ کریں** پر ٹیپ کریں، اور VPN پیغام کی تصدیق کریں۔

مفت سرور اجنبیوں کے ہوتے ہیں، جو دیکھ سکتے ہیں کہ آپ کون سی ویب سائٹس کھولتے ہیں۔ ان پر بینکنگ اور پاس ورڈ درج کرنے سے بچیں ([یہ کتنا محفوظ ہے؟](is-it-safe.ur.md))۔

## کام نہ کرے تو

- **“There was a problem parsing the package.” (“پیکیج پارس کرنے میں مسئلہ پیش آیا۔”)** اکثر ٹیبلٹ پر Fire OS 6 یا پرانا (Android 7.1 یا پرانا) ہوتا ہے، یا ڈاؤن لوڈ ادھورا ہے۔ فائل مٹا دیں اور پہلے اپنا Fire OS ورژن جانچیں۔
- غلط آرکیٹیکچر کی خرابی۔ اسی ڈاؤن لوڈ صفحے سے `ARMv7` `.apk` آزمائیں۔
- نامعلوم ڈویلپر کی تنبیہ۔ Amazon Appstore کے باہر یہ معمول ہے۔ اگر کوئی تنبیہ مالویئر یا وائرس کے بارے میں بتائے تو رک جائیں اور سیکیورٹی جانچ بند نہ کریں۔
- دوسرا راستہ چاہیے۔ کسی [کمپیوٹر](tv-console-router.ur.md#old-phone) یا [Android فون](share-from-phone.ur.md) سے Wi-Fi پراکسی کے ذریعے VPN شیئر کریں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
