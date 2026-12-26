---
layout: guide
lang: ur
title: "ایک فائل میں انکرپٹڈ DNS اور ایک سطر والا Wi-Fi پراکسی"
description: "Proxy Workbench میں بغیر ایپ iPhone کے لیے کیا دستیاب ہے: انکرپٹڈ DNS پروفائل اور ایک سطر والا خودکار Wi-Fi پراکسی۔"
entrance: open
order: 14.6
---

# ایک فائل میں انکرپٹڈ DNS اور ایک سطر والا Wi-Fi پراکسی

[English](iphone-dns-proxy.md)

دونوں طریقے پہلے ہی Proxy Workbench میں موجود ہیں اور اسی Wi-Fi پر موجود کمپیوٹر کے ذریعے کام کرتے ہیں: انکرپٹڈ DNS پروفائل ٹرمینل سے دیا جاتا ہے، اور ایک سطر والا Wi-Fi پراکسی سیدھے کمپیوٹر کی ایپ کے اندر موجود ہے۔ گھر کے Wi-Fi کے باہر یہ دونوں مکمل VPN کا متبادل نہیں ہیں۔

## ایک فائل میں انکرپٹڈ DNS (iOS 14 اور نئے ورژن)

ایک `.mobileconfig` پروفائل Cloudflare (`cloudflare`)، Google (`google`)، Quad9 (`quad9`) یا AdGuard (`adguard`) کے ذریعے DNS درخواستوں کو انکرپٹ کرتا ہے۔ یہ VPN نہیں ہے: یہ صرف سادہ بلاکس سے DNS درخواستیں چھپاتا ہے اور آپ کا IP پتہ نہیں بدلتا ([پراکسی، VPN، Tor یا DNS](vpn-proxy-tor-dns.ur.md))۔

1. کمپیوٹر پر ٹرمینل میں یہ کمانڈ چلائیں:

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   آپ `cloudflare` کی جگہ `google`، `quad9` یا `adguard` لکھ سکتے ہیں۔
2. اسی Wi-Fi پر iPhone کیمرے سے QR کوڈ اسکین کریں اور صفحہ **Safari** میں کھولیں (دوسرے براؤزر پروفائل انسٹال نہیں کریں گے)۔ آپ کے کمپیوٹر کے سرٹیفکیٹ کے بارے میں وارننگ معمول کی بات ہے: صرف تب آگے بڑھیں جب پتہ مطابقت رکھتا ہو۔
3. **Download the setting** اور **Allow** پر ٹیپ کریں۔
4. 8 منٹ کے اندر **Settings → Profile Downloaded** کھولیں اور **Install** پر ٹیپ کریں ([Apple](https://support.apple.com/102400))۔

بعد میں پروفائل ہٹانے کے لیے **Settings → General → VPN & Device Management** کھولیں اور **Remove Profile** پر ٹیپ کریں ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web))۔ ویب سائٹ یا ڈیسک ٹاپ ایپ میں ابھی بٹن یا براہ راست `.mobileconfig` ڈاؤن لوڈ موجود نہیں: فی الحال یہ صرف ٹرمینل سے کام کرتا ہے۔ مزید تفصیل: [کمپیوٹر سے فون کنیکٹ کریں](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone)۔

## Wi-Fi میں ایک سطر والا پراکسی

یہ طریقہ iPhone پر کوئی ایپ انسٹال کیے بغیر Safari اور زیادہ تر iPhone ایپس کو آپ کے کمپیوٹر کے Proxy Workbench کنکشن سے گزارتا ہے ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios))۔

کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔

1. کمپیوٹر پر **Internet** (انٹرنیٹ) کھولیں، **Connect** (کنیکٹ کریں) دبائیں اور **You are connected** (آپ کنیکٹ ہو گئے ہیں) آنے کا انتظار کریں۔
2. **All ways and settings → Connect a phone, a TV, a console or a router → iPhone → Without apps, over this Wi-Fi** (تمام طریقے اور ترتیبات → فون، TV، کنسول یا راؤٹر کنیکٹ کریں → iPhone → بغیر ایپس کے، اسی Wi-Fi پر) دبائیں۔ (ٹرمینل: `proxy-workbench unblock share --wifi`۔)
3. iPhone پر QR کوڈ اسکین کریں اور **Copy the address** (پتہ نقل کریں) پر ٹیپ کریں۔
4. **Settings → Wi-Fi** کھولیں، اپنے نیٹ ورک کے ساتھ “i” پر ٹیپ کریں، نیچے **Configure Proxy** کھولیں، **Automatic** منتخب کریں، **URL** میں پتہ چسپاں کریں اور **Save** پر ٹیپ کریں۔
5. فون کے صفحے پر واپس جائیں اور **Check** (جانچیں) پر ٹیپ کریں۔

**حدود:** یہ صرف تب تک کام کرتا ہے جب تک کمپیوٹر اسی Wi-Fi میں آن ہو (آس پاس کمپیوٹر کے بغیر دور سے چلنے والا ایک سطر پراکسی موجود نہیں ہے)۔ کالز، گیمز، ای میل اور کچھ میسنجرز کمپیوٹر سے باہر جاتے ہیں۔ کام ختم ہونے پر **Configure Proxy** کو واپس **Off** پر رکھیں، ورنہ کمپیوٹر بند ہونے پر ویب سائٹس رک جائیں گی۔ مزید تفصیل: [iPhone کنیکٹ کریں: تین طریقے](phone-iphone.ur.md#2-ایپس-کے-بغیر-اس-wi-fi-کے-ذریعے)۔

اگر آپ کا کمپیوٹر مفت سرور استعمال کرتا ہے تو وہ اجنبی لوگ چلاتے ہیں اور دیکھتے ہیں کہ آپ کون سی ویب سائٹس کھولتے ہیں۔ ان کے ذریعے پاس ورڈ نہ لکھیں اور بینک نہ کھولیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
