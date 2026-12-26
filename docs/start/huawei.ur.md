---
layout: guide
lang: ur
title: "Huawei فون یا ٹیبلیٹ پر VPN"
description: "جانچیں کہ آپ کے Huawei آلے پر EMUI/HarmonyOS 2 سے 4 ہے یا HarmonyOS NEXT (5+) تاکہ Workbench VPN انسٹال کریں یا پراکسی استعمال کریں۔"
entrance: open
order: 2.3
---

# Huawei فون یا ٹیبلیٹ پر VPN

[English](huawei.md)

آپ Huawei آلے پر Workbench VPN چاہتے ہیں، اور یہ واضح نہیں ہے کہ `.apk` فائل انسٹال ہوگی یا آپ کو کمپیوٹر پراکسی استعمال کرنا ہوگا۔

## Android مطابقت جانچیں

Settings → About phone (ترتیبات ← فون کے بارے میں) دیکھیں ([Huawei سپورٹ](https://consumer.huawei.com/en/support/) اور [Huawei ڈویلپرز](https://developer.huawei.com/consumer/en/) دیکھیں):

| سسٹم ورژن | کیا Workbench VPN چل سکتا ہے؟ | کیا کریں |
| --- | --- | --- |
| EMUI 10 سے 14 | اگر آلہ Android 10 یا اس سے نیا سپورٹ کرتا ہو | نیچے دیے گئے طریقے سے Workbench VPN براہ راست انسٹال کریں |
| Android ایپ سپورٹ کے ساتھ HarmonyOS 2 سے 4 | اگر آلہ Android 10 یا اس سے نیا سپورٹ کرتا ہو | نیچے دیے گئے طریقے سے Workbench VPN براہ راست انسٹال کریں |
| EMUI 9 یا پرانا (Android 9 یا پرانا) | نہیں | [کمپیوٹر](tv-console-router.ur.md#old-phone) یا [دوسرے فون](share-from-phone.ur.md) سے Wi-Fi پراکسی استعمال کریں |
| HarmonyOS NEXT / HarmonyOS 5+ | نہیں | Android `.apk` فائلیں نہیں چلاتا؛ [کمپیوٹر](tv-console-router.ur.md)، [دوسرے فون](share-from-phone.ur.md) یا [راؤٹر](home-router.ur.md) سے پراکسی استعمال کریں |

## EMUI 10+ یا HarmonyOS 2 سے 4 (Android) پر انسٹال کریں

1. [ڈاؤن لوڈ صفحہ](https://proxyworkbench.com/download.ur.html#android) کھولیں اور `ARM64` والی `.apk` فائل ڈاؤن لوڈ کریں۔
2. Settings → Security (یا Security & privacy) → More settings → Install apps from external sources کھولیں اور اپنے براؤزر کو اجازت دیں۔
3. ڈاؤن لوڈ کی گئی `.apk` کھولیں۔ اگر HarmonyOS App Guard تنبیہ کرے کہ ایپ AppGallery سے نہیں ہے تو صرف اسی صورت آگے بڑھیں جب آپ نے اسے ہمارے سرکاری صفحے سے ڈاؤن لوڈ کیا ہو اور SHA-256 جانچا ہو۔
4. Workbench VPN کھولیں، **شروع کریں** پر ٹیپ کریں، پھر **کنیکٹ کریں** پر، اور VPN کی اجازت قبول کریں۔
5. قدم 2 والی بیرونی ذرائع کی اجازت بند کر دیں۔ چاہیں تو Settings → Battery → App launch کھولیں، Workbench VPN تلاش کریں، Manage automatically بند کر کے Run in background چالو رکھیں تاکہ فون VPN کو بند نہ کرے۔

مفت سرور اجنبی لوگوں کے ہوتے ہیں اور وہ دیکھ سکتے ہیں کہ آپ کون سی ویب سائٹس کھولتے ہیں۔ ان پر بینکنگ اور پاس ورڈ استعمال کرنے سے گریز کریں ([یہ کتنا محفوظ ہے؟](is-it-safe.ur.md))۔

## کام نہ کرے تو

- فائل نہیں کھلتی یا غیر مطابقت پذیر کہتی ہے۔ ہو سکتا ہے آپ کے آلے پر HarmonyOS NEXT (5+) یا EMUI 9 یا اس سے پرانا ورژن ہو۔ [کمپیوٹر](tv-console-router.ur.md) یا [Android فون](share-from-phone.ur.md) سے Wi-Fi پراکسی، یا [اپنے سرور والا راؤٹر](home-router.ur.md) استعمال کریں۔
- سسٹم میلویئر یا وائرس کی اطلاع دیتا ہے۔ فوراً رک جائیں اور تنبیہ کو نظرانداز نہ کریں؛ ڈاؤن لوڈ صفحے پر فائل کا SHA-256 جانچیں۔
- اسکرین بند ہونے پر VPN کٹ جاتا ہے۔ قدم 5 کی App launch بیٹری ترتیب جانچیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
