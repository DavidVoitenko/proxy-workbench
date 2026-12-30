---
layout: guide
lang: ur
title: "Fire TV Stick: ہماری VPN ایپ انسٹال کریں"
description: "Fire OS 7 یا نئے ورژن والے Fire TV پر Workbench VPN لگائیں، ریموٹ سے استعمال کریں اور ہٹائیں۔"
entrance: open
order: 20.6
---

# Fire TV Stick: ہماری VPN ایپ انسٹال کریں

[English](fire-tv.md)

**آپ کو یہ بٹن چاہیے: کنیکٹ کریں**

## کیا یہ میرے Fire TV پر چلے گی

Settings ← My Fire TV (یا Device & Software) ← About کھولیں اور سسٹم کا ورژن دیکھیں۔

- **Fire OS 7 یا نیا:** ایپ انسٹال ہو سکتی ہے۔ [Amazon کی فہرست](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) کے مطابق ان میں Fire TV Stick 4K (2023)، 4K Max (2023) اور 4K Plus (2025) شامل ہیں۔ ان میں تیسری نسل کی Stick، Stick Lite اور پہلی 4K Max شامل ہیں۔
- **Fire OS 6 یا پرانا:** یہ انسٹال نہیں ہوگی، کیونکہ ہماری ایپ کو Android 8 چاہیے اور [Fire OS 6 درحقیقت Android 7.1 ہے](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html)۔
- **Vega OS:** ہماری Android فائل وہاں انسٹال نہیں ہوتی۔ ایسے اسٹکس میں مثال کے طور پر 4K Select اور 2026 والے اسٹکس شامل ہیں، [فہرست دیکھیں](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html)۔

اگر یہ موزوں نہیں ہے تو کمپیوٹر سے HDMI کیبل استعمال کریں یا [اپنے سرور والا روٹر](tv-console-router.ur.md#تجربہ-کار-صارفین-کے-لیے-روٹر) لگائیں۔

## ہماری Android ایپ انسٹال کریں

1. Settings ← My Fire TV ← About کھولیں، ڈیوائس کا نام منتخب کریں اور درمیانی بٹن 7 بار دبائیں۔ Developer Options ظاہر ہو جائے گا۔
2. Amazon Appstore میں ایسی ایپ انسٹال کریں جو پتے سے فائلیں ڈاؤن لوڈ کرے، جیسے Downloader۔
3. Developer Options میں اس ایپ کے لیے [نامعلوم ذرائع سے ایپس کی اجازت دیں](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (یا Install unknown apps)۔
4. اس میں [ڈاؤن لوڈ صفحہ](https://proxyworkbench.com/download.ur.html) کھولیں اور `android-armv7.apk` فائل لیں ([کون سی فائل لیں](../phone/personal-vpn-android.md#which-file-to-take))۔ اگر Fire TV اسے رد کرے تو `android-arm64.apk` لیں۔
5. اسے انسٹال کریں، **Workbench VPN** کھولیں، اور قدم 3 والی اجازت دوبارہ بند کر دیں۔
6. **کنیکٹ کریں** دبائیں، **سمجھ گیا، کنیکٹ کریں** (اجنبیوں کے سرور سمیت) یا **اجنبیوں کے سرور کے بغیر** منتخب کریں، اور VPN کی درخواست قبول کریں۔

اجنبیوں کے سرور کے ذریعے پاس ورڈ درج نہ کریں اور نہ بینک کھولیں۔

## ہماری Android ایپ میں ریموٹ

- تیر روشن خاکہ آگے پیچھے کرتے ہیں، درمیانی بٹن دباتا ہے، اور Back پچھلے صفحے پر لوٹاتا ہے۔
- **مرکزی صفحہ**، **ملک** اور **مزید** تک پہنچنے کے لیے آخری قطار سے نیچے دبائیں۔
- TV میں کیمرا نہیں ہوتا: وہاں آپ کے اپنے سرور کا QR کوڈ اسکین نہیں کیا جا سکتا۔
- اگر ایپ کہے کہ Android نے اجازت کی ونڈو نہیں دکھائی، تو VPN شروع نہیں ہو سکتا۔ مستقل کے طور پر سیٹ کیا ہوا دوسرا VPN بند کر دیں۔ اگر اس سے مدد نہ ملے تو کیبل یا روٹر استعمال کریں۔

## ایپ ہٹائیں

**منقطع کریں** دبائیں، پھر Fire TV پر Settings ← Applications ← Manage Installed Applications ← Workbench VPN ← [Uninstall](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48) کھولیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
