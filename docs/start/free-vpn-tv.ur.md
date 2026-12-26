---
layout: guide
lang: ur
title: "Smart TV اور TV باکسز کے لیے مفت VPN"
description: "Android TV، Google TV اور Fire TV (Fire OS 8+) پر براہ راست Workbench VPN انسٹال کریں، یا Samsung، LG اور Apple TV کے لیے سچے طریقے دیکھیں۔"
entrance: open
order: 65
---

# Smart TV اور TV باکسز کے لیے مفت VPN

[English](free-vpn-tv.md)

Android TV، Google TV (Android 10+) اور Fire TV (Fire OS 8+) پر آپ **Workbench VPN** براہ راست TV پر اکاؤنٹ کے بغیر مفت انسٹال کر سکتے ہیں۔ Samsung (Tizen)، LG (webOS)، Apple TV (tvOS) اور Roku پر ہماری ایپ انسٹال نہیں ہو سکتی، اس لیے HDMI اسکرین مررنگ، روٹر یا نیچے دیا گیا کوئی دوسرا طریقہ استعمال کریں۔

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ur.html">Proxy Workbench ڈاؤن لوڈ کریں</a></p>

## Android TV، Google TV یا Fire TV پر انسٹال کرنے کا طریقہ

1. اپنے TV میں **Settings → About** کے نیچے سسٹم چیک کریں ([برانڈ گائیڈ](tv-brands.ur.md))۔ آپ کو Android 10 یا نیا، یا Fire OS 8 یا نیا ورژن چاہیے ([Fire TV گائیڈ](fire-tv.ur.md))۔
2. [ڈاؤن لوڈ صفحے](https://proxyworkbench.com/download.ur.html) سے TV براؤزر/Downloader، USB اسٹک، یا Android فون سے **Wi-Fi سے شیئر کریں** کے ذریعے APK (`android-arm64.apk`، یا رد ہونے پر `android-armv7.apk`) TV پر ڈالیں ([تفصیلات](android-tv.ur.md))۔
3. Developer options کھولیں (Build یا آلے کے نام پر 7 بار OK دبائیں) اور اپنے براؤزر، Downloader یا فائل مینیجر کے لیے نامعلوم ایپس انسٹال کرنے کی اجازت دیں۔
4. **Workbench VPN** انسٹال کریں اور کھولیں۔ فوکس **کنیکٹ کریں** پر ہوتا ہے: **OK** دبائیں، **سمجھ گیا، کنیکٹ کریں** یا **اجنبیوں کے سرور کے بغیر** چنیں، اور Android کے VPN پیغام کی تصدیق کریں۔
5. اس کے بعد نامعلوم ایپس کی اجازت بند کر دیں۔ اگر آپ ری اسٹارٹ کے بعد ہمیشہ آن VPN چاہتے ہیں تو **مزید ← خودکار چالو کریں** استعمال کریں۔

مفت سرور اجنبی لوگ چلاتے ہیں اور ویڈیو کے دوران بند ہو سکتے ہیں: ان کے ذریعے حساس اکاؤنٹس میں سائن ان نہ کریں ([یہ کتنا محفوظ ہے؟](is-it-safe.ur.md))۔ روزمرہ مستحکم ویڈیو کے لیے [آپ کا اپنا سرور](own-server.ur.md) بہتر کام کرتا ہے۔

## کیا میں Samsung، LG یا Apple TV پر ایپ انسٹال کر سکتا ہوں؟

نہیں۔ عام Samsung (Tizen)، LG (webOS)، Apple TV (tvOS)، Roku، VIDAA اور Titan OS ماڈلز Android APK نہیں چلا سکتے۔ کمپیوٹر سے HDMI کیبل یا پوری اسکرین کی مررنگ، [آپ کے اپنے سرور](tv-console-router.ur.md) کے ساتھ روٹر، Linux [ہوم گیٹ وے](home-gateway.ur.md)، یا tvOS 17+ پر App Store کا مفت VPN استعمال کریں ([Samsung اور LG](tv-samsung-lg.ur.md)، [Apple TV](apple-tv.ur.md))۔

## میرے TV باکس کے لیے کون سی APK فائل ٹھیک ہے؟

پہلے `android-arm64.apk` آزمائیں۔ اگر TV یا باکس اسے غیر مطابقت پذیر کہہ کر رد کر دے تو اسی [ڈاؤن لوڈ صفحے](https://proxyworkbench.com/download.ur.html#android) سے `android-armv7.apk` انسٹال کریں۔

## کیا فون ویڈیو پلیئر سے کاسٹ کرنے میں فون کا VPN استعمال ہوتا ہے؟

عام طور پر نہیں۔ ویڈیو پلیئر کے اندر موجود cast یا AirPlay بٹن TV کو ویڈیو براہ راست لوڈ کرنے کو کہتا ہے، جس سے فون کا VPN چھوٹ جاتا ہے۔ اس کے بجائے پوری اسکرین مرر کریں یا HDMI پر کمپیوٹر جوڑیں (کچھ معاوضہ شدہ سروسز مررنگ کو روکتی ہیں)۔

## اگر کام نہ کرے

- **APK انسٹال نہیں ہوتی۔** تصدیق کریں کہ Android 10 یا نیا ورژن ہے اور `android-armv7.apk` آزمائیں۔
- **Android VPN کا پیغام نہیں آتا۔** کچھ TV باکسز سسٹم VPN ڈائیلاگ ہٹا دیتے ہیں۔ اس کے بجائے HDMI کیبل یا روٹر استعمال کریں۔
- **دستی پراکسی شیئرنگ بند ہونے کے بعد TV کا انٹرنیٹ چلا گیا۔** TV کی نیٹ ورک ترتیبات میں دستی پراکسی بند کر دیں۔
- **مفت سرورز پر ویڈیو رکتی یا بفر کرتی ہے۔** دوسرا ملک چنیں یا [آپ کا اپنا سرور](own-server.ur.md) استعمال کریں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کو لکھیں۔
