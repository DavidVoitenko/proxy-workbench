---
layout: guide
lang: ur
title: "VPN کے ذریعے Apple TV"
description: "اپنے سرور کے لیے مفت App Store ایپ سے Apple TV (tvOS 17 یا نیا) پر VPN سیٹ اپ کریں، یا ایپس انسٹال کیے بغیر Linux ہوم گیٹ وے استعمال کریں۔"
entrance: open
order: 20.8
---

# VPN کے ذریعے Apple TV

[English](apple-tv.md)

ہماری اپنی ایپ Apple TV پر نہیں چلتی۔ آپ کے پاس دو اہم طریقے ہیں: Apple TV (tvOS 17 یا نیا ورژن) پر کسی دوسرے ڈویلپر کی مفت VPN ایپ انسٹال کریں جس میں آپ اپنا سرور یا ہماری کھلی فہرست شامل کریں، یا Apple TV پر کچھ بھی انسٹال کیے بغیر تار سے جڑے Linux کمپیوٹر پر ہمارا [ہوم گیٹ وے](home-gateway.ur.md) چلائیں۔

## 1. Apple TV پر مفت App Store ایپ (tvOS 17 یا نیا ورژن)

[tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes) کے بعد سے Apple TV HD اور Apple TV 4K مقامی VPN ایپس کو سپورٹ کرتے ہیں۔ یہ کلائنٹ ایپس App Store پر ایپ کے اندر کسی خریداری کے بغیر مفت ہیں (امریکی اسٹور میں تصدیق شدہ؛ یہ اس پروجیکٹ کے باہر بنی ہیں، اور دستیابی آپ کے Apple اکاؤنٹ کے ملک پر منحصر ہے):

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552)، ڈویلپر Supernova Nebula LLC، tvOS 17.0 یا نیا)۔
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274)، ڈویلپر Flyfrog LLC، tvOS 17.6 یا نیا)۔

مراحل:

1. Apple TV پر App Store کھولیں اور **Karing** یا **Happ - Proxy Utility for TV** انسٹال کریں۔ ڈویلپر کا نام جانچیں تاکہ کوئی نقلی ایپ انسٹال نہ ہو جائے۔
2. [اپنے سرور](i-have-a-key.ur.md) کا لنک تیار کریں، یا [سروروں کے صفحے](https://proxyworkbench.com/servers.ur.html) سے کسی ملک کی فہرست کا لنک کاپی کریں۔
3. اپنا لنک Apple TV پر شامل کرنے کے لیے ایپ کی امپورٹ اسکرین (فون یا ویب پتے سے) کی ہدایات پر عمل کریں۔
4. کنکشن شروع کریں اور tvOS VPN پیغام کی اجازت دیں۔

کھلی فہرست کے مفت سرور اجنبیوں کے ہوتے ہیں جو دیکھ سکتے ہیں کہ کون سی ویب سائٹس کھلتی ہیں: ان کے ذریعے حساس اکاؤنٹس یا بینکنگ میں سائن ان نہ کریں ([یہ کتنا محفوظ ہے؟](is-it-safe.ur.md))۔

## 2. Linux پر ہوم گیٹ وے (Apple TV پر کوئی ایپ نہیں)

یہ پرانے ماڈلز سمیت کسی بھی Apple TV ماڈل پر روٹر بدلے بغیر کام کرتا ہے۔ آپ کو ایک ہمیشہ آن Linux کمپیوٹر چاہیے جو ایتھرنیٹ کیبل سے روٹر کے ساتھ جڑا ہو اور جس پر Docker چل رہا ہو۔ پہلے جانچیں کہ [کیا یہ میرے لیے موزوں ہے](home-gateway.ur.md#کیا-یہ-میرے-لیے-موزوں-ہے)۔

1. کنٹینر شروع کریں اور [پورے گھر کے لیے VPN](home-gateway.ur.md#سیٹ-اپ) سے `steps` کمانڈ چلائیں۔
2. Apple TV پر **Settings → Network** کھولیں اور اپنا **Wi-Fi** یا **Ethernet** کنکشن منتخب کریں۔
3. **Configure IP** کھولیں، **Manual** چنیں، اور `steps` کا دکھایا ہوا ڈیوائس کا IP پتہ، سب نیٹ ماسک اور روٹر (کنٹینر کا پتہ) درج کریں۔
4. **Configure DNS** کھولیں، **Manual** چنیں، اور کنٹینر کا پتہ درج کریں۔
5. اپنے روٹر کی ترتیبات میں IPv6 بند کر دیں تاکہ ٹریفک صرف IPv4 والے گیٹ وے کو نظر انداز نہ کرے ([IPv6 جانچیں](home-gateway.ur.md#ipv6-جانچیں))۔

Apple TV کو عام انٹرنیٹ پر واپس لانے کے لیے **Configure IP** اور **Configure DNS** کو دوبارہ **Automatic** پر کر دیں۔

## دوسرے طریقے

- **AirPlay پوری اسکرین کی مررنگ:** Mac، iPhone یا iPad پر VPN آن کریں اور پوری اسکرین Apple TV پر مرر کریں ([Apple AirPlay](https://support.apple.com/en-us/102661))۔ ویڈیو پلیئر کے اندر موجود AirPlay بٹن VPN سے باہر چلتا ہے کیونکہ Apple TV ویڈیو خود لوڈ کرتا ہے۔
- **HDMI کیبل یا روٹر:** کمپیوٹر کو HDMI سے جوڑیں، یا [اپنے سرور کے ساتھ روٹر](tv-console-router.ur.md#تجربہ-کار-صارفین-کے-لیے-روٹر) سیٹ اپ کریں۔

عام Apple TV ماڈلز میں Wi-Fi کی ترتیبات کے تحت دستی پراکسی مینو نہیں ہوتا؛ tvOS پر دستی پراکسی کے لیے MDM کنفیگریشن پروفائلز درکار ہوتے ہیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
