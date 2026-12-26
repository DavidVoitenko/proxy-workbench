---
layout: guide
lang: ur
title: "iPhone پر ایک ایپ کے لیے VPN بند کریں"
description: "iOS عام طور پر ایک ایپ کو VPN سے باہر نکالنے کی اجازت کیوں نہیں دیتا، اور iPhone پر کون سے عملی متبادل موجود ہیں۔"
entrance: open
order: 14.4
---

# iPhone پر ایک ایپ کے لیے VPN بند کریں

[English](iphone-exclude-app.md)

iOS عام طور پر کسی عام VPN ایپ کو نام سے دوسری ایپ خارج کرنے کی اجازت نہیں دیتا۔ Apple صرف MDM کے ذریعے کسی ادارے کے زیرِ انتظام آلات پر Per-App VPN اصولوں کی اجازت دیتا ہے ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web))۔ یہی وجہ ہے کہ نہ [Hiddify](https://apps.apple.com/app/id6596777532) اور نہ [Karing](https://apps.apple.com/app/id6472431552) میں Android جیسی ایپ استثنیٰ کی فہرست موجود ہے۔

## اس کی جگہ کیا استعمال کریں

### 1. ویب سائٹ کے نام (ڈومین) کے لحاظ سے اصول

اگر کوئی سروس VPN قبول نہیں کرتی تو اس کا ڈومین (مثلاً آپ کے بینک کا ڈومین) [Karing](https://apps.apple.com/app/id6472431552) یا [Streisand](https://apps.apple.com/app/id6450534064) کے براہ راست راؤٹنگ اصولوں میں شامل کریں۔ اس ڈومین کی درخواستیں براہ راست جائیں گی جبکہ باقی ٹریفک VPN کے اندر رہے گا۔

### 2. وہ ایپ کھلی رہنے کے دوران VPN بند رکھیں

Apple کی **Shortcuts** ایپ ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) اور **Karing** کے ساتھ دو آٹومیشن بنائیں:

1. **Automation → + → App**: ایپ منتخب کریں، **Is Opened** چنیں، **Run Immediately** منتخب کریں اور VPN بند کرنے کے لیے **Karing** کا ایکشن شامل کریں۔
2. **Is Closed** کے ساتھ ایک دوسری آٹومیشن بنائیں جو **Karing** دوبارہ آن کر دے۔

مکمل مراحل [iPhone پر VPN کا خودکار آغاز](iphone-auto-vpn.ur.md) میں دیکھیں۔ نوٹ کریں کہ جب تک وہ ایپ کھلی رہے گی، iPhone کا سارا ٹریفک VPN کے بغیر براہ راست جائے گا۔

### 3. ایپ کے اندر علاقائی اصول

سیٹ اپ کے دوران اپنا موجودہ ملک منتخب کریں: [Hiddify](https://apps.apple.com/app/id6596777532) میں **Region** یا [Karing](https://apps.apple.com/app/id6472431552) میں **Country Or Region**۔ اس سے خود کی فہرست بنائے بغیر بہت سی مقامی ویب سائٹس خود بخود براہ راست چلتی ہیں۔

### 4. گھر میں کمپیوٹر کے ذریعے

جب آپ کا iPhone **Without apps, over this Wi-Fi** (بغیر ایپس کے، اسی Wi-Fi پر) سے Proxy Workbench سے جڑا ہو ([ہدایت](phone-iphone.ur.md#2-ایپس-کے-بغیر-اس-wi-fi-کے-ذریعے)) تو کمپیوٹر پر **All ways and settings → Choose which sites go through the connection → All except** (تمام طریقے اور ترتیبات → منتخب کریں کہ کون سی ویب سائٹس کنکشن سے جائیں → سب سوائے) کھولیں، ڈومین شامل کریں اور **Save** (محفوظ کریں) دبائیں۔

Android اور کمپیوٹر پر ایک ایپ کو نام سے خارج کرنا براہ راست کام کرتا ہے ([VPN کے ذریعے ایک پروگرام](one-program.ur.md))۔

## ذہن میں رکھیں

جو بھی ویب سائٹ یا ایپ براہ راست جاتی ہے، اسے آپ کا اصل IP پتہ نظر آتا ہے، اور آپ کا انٹرنیٹ فراہم کنندہ دیکھتا ہے کہ آپ اسے کھول رہے ہیں۔ بینکنگ، پاس ورڈز اور ادائیگیوں کے لیے عام طور پر اجنبیوں کے مفت سرور استعمال کرنے کے بجائے براہ راست جانا زیادہ محفوظ ہے۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
