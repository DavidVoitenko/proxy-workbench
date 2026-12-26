---
layout: guide
lang: ur
title: "iPhone اپ ڈیٹ کے بعد VPN خراب ہو گیا: ترتیب وار جانچیں"
description: "اگر iOS اپ ڈیٹ کے بعد VPN کنیکٹ نہ ہو یا ویب سائٹس نہ کھولے تو آسان سے مشکل کی طرف چھ جانچیں۔"
entrance: open
order: 14.3
---

# iPhone اپ ڈیٹ کے بعد VPN خراب ہو گیا: ترتیب وار جانچیں

[English](iphone-after-update.md)

iOS اپ ڈیٹ کے بعد VPN زیادہ تر اس لیے رک جاتا ہے کہ مفت سروروں کی فہرست پرانی ہو گئی ہے، ایپ کو App Store سے اپ ڈیٹ کی ضرورت ہے، یا محفوظ VPN کنفیگریشن دوبارہ بنانی پڑے گی۔ نیچے دیے گئے مراحل آسان سے مشکل کی طرف چلتے ہوئے آزمائیں اور جیسے ہی ویب سائٹس کھل جائیں، رک جائیں۔

## 1. عام انٹرنیٹ جانچیں اور iPhone ری اسٹارٹ کریں

ایپ میں VPN بند کریں اور کوئی بھی عام ویب سائٹ کھولیں۔ اگر کچھ نہیں کھلتا تو پہلے اپنا Wi-Fi یا موبائل ڈیٹا جانچیں، پھر iPhone کو ری اسٹارٹ کریں۔

## 2. سروروں کی فہرست تازہ کریں

مفت سرور زیادہ دیر نہیں چلتے۔

- [Hiddify](https://apps.apple.com/app/id6596777532) میں پروفائل کارڈ پر دو تیروں والے بٹن پر ٹیپ کریں۔
- [Karing](https://apps.apple.com/app/id6472431552) میں **My Profiles** (میری پروفائلز) کھولیں اور تیر والے بادل پر ٹیپ کریں۔
- اس سے بات نہ بنے تو [سرور کے صفحے](https://proxyworkbench.com/servers.ur.html) سے اپنے ملک کے علاوہ کوئی دوسرا ملک منتخب کریں۔

## 3. App Store میں ایپ اپ ڈیٹ کریں

App Store کھولیں اور [Hiddify](https://apps.apple.com/app/id6596777532)، [Karing](https://apps.apple.com/app/id6472431552)، [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215)، [Streisand](https://apps.apple.com/app/id6450534064) یا [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) کی کوئی بھی دستیاب اپ ڈیٹ انسٹال کریں۔ iOS کی بڑی اپ ڈیٹ کے بعد ڈویلپر اکثر ٹنل کی خرابیاں درست کرتے ہیں۔

## 4. دوسرا VPN، Wi-Fi پراکسی، DNS اور تاریخ جانچیں

- **Settings → General → VPN & Device Management** کھولیں ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web))۔ کوئی بھی دوسرا VPN بند کریں اور **DNS** جانچیں: پرانا DNS پروفائل ٹکرا سکتا ہے۔
- **Settings → Wi-Fi** کھولیں، اپنے نیٹ ورک کے ساتھ “i” پر ٹیپ کریں اور **Configure Proxy** دیکھیں۔ اگر آپ اپنے کمپیوٹر سے انٹرنیٹ شیئر نہیں کر رہے تو اسے **Off** رکھیں۔
- یقینی بنائیں کہ تاریخ اور وقت خودکار سیٹ ہوں: غلط گھڑی خفیہ کنکشن توڑ دیتی ہے۔

## 5. VPN کنفیگریشن حذف کر کے دوبارہ بنائیں

1. **Settings → General → VPN & Device Management → VPN** کھولیں ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web))۔
2. ایپ کے ساتھ “i” پر ٹیپ کریں، **Delete VPN** پر ٹیپ کریں اور تصدیق کریں۔
3. ایپ دوبارہ کھولیں، کنیکٹ پر ٹیپ کریں، **Allow** پر ٹیپ کریں اور اپنا iPhone پاس کوڈ درج کریں۔

اگر آپ IKEv2 پروفائل استعمال کرتے ہیں تو نوٹ کریں کہ iOS 26 سے Apple نے پرانے سائفرز (DES، 3DES، SHA-1 اور کمزور کی گروپس) ختم کر دیے ہیں۔ آپ کو AES-256-GCM اور SHA2-256 والا نیا پروفائل چاہیے۔

## 6. دوسری ایپ آزمائیں یا نیٹ ورک سیٹنگز ری سیٹ کریں

اگر ایک ایپ پھر بھی نہ چلے تو وہی فہرست [پانچ ایپس کی جدول](iphone-apps.ur.md) میں سے دوسری ایپ میں شامل کریں۔ آخری چارے کے طور پر **Settings → General → Transfer or Reset iPhone → Reset → Reset Network Settings** کھولیں ([Apple](https://support.apple.com/guide/iphone/iphea1c2fe48/ios))۔ اس سے محفوظ Wi-Fi پاس ورڈ اور دستی VPN صاف ہو جاتے ہیں، جبکہ آپ کی تصاویر، ایپس اور فائلیں محفوظ رہتی ہیں۔

متعلقہ ہدایات: [کسی بھی VPN کو بند یا ختم کرنے کا طریقہ](turn-off-vpn.ur.md) · [کنیکٹ ہے، لیکن کچھ نہیں کھلتا](connected-but-nothing-opens.ur.md)۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
