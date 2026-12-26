---
layout: guide
lang: ur
title: "VPN کے ذریعے Xbox: ہاٹ اسپاٹ، کیبل یا روٹر"
description: "Xbox میں پراکسی کی ترتیب نہیں ہوتی۔ کام کرنے والے طریقے: Windows ہاٹ اسپاٹ، کمپیوٹر سے کیبل یا روٹر۔"
entrance: open
order: 19
---

# VPN کے ذریعے Xbox: ہاٹ اسپاٹ، کیبل یا روٹر

[English](xbox.md)

Xbox Series X|S اور Xbox One کے نیٹ ورک مینو میں پراکسی کی ترتیب نہیں ہوتی۔ Settings → General → Network settings → Advanced settings میں صرف IP، DNS، متبادل MAC پتہ، متبادل پورٹ اور QoS ٹیگز ہوتے ہیں۔ آپ فون یا کمپیوٹر کا پتہ اور پورٹ درج نہیں کر سکتے۔ پورے کمپیوٹر پر VPN والا Windows کمپیوٹر یا روٹر استعمال کریں۔

**آپ کو کیا چاہیے:** Xbox Series X|S یا Xbox One، اور یا تو Proxy Workbench چلانے والا Windows کمپیوٹر یا آپ کے اپنے سرور والا روٹر۔

**آپ کو یہ بٹن چاہیے: Entire computer (پورا کمپیوٹر)**

## Windows کمپیوٹر پر موبائل ہاٹ اسپاٹ

کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔

1. Windows پر Proxy Workbench کھولیں اور بائیں طرف **Internet** (انٹرنیٹ) منتخب کریں۔ ایپ ابھی نہیں ہے؟ [ڈاؤن لوڈ کریں](https://proxyworkbench.com/download.ur.html) اور [محفوظ طریقے سے کھولیں](../program/download-warnings.md#if-your-system-warns-about-a-download)۔ **Connect** (کنیکٹ کریں) دبائیں۔
2. **All ways and settings** (تمام طریقے اور ترتیبات) کھولیں اور **Entire computer** (پورا کمپیوٹر) آن کریں۔ Windows اجازت مانگے تو **Yes** (ہاں) دبائیں اور **All browsers and apps** (تمام براؤزر اور ایپس) دکھائی دینے کا انتظار کریں۔ دیکھیں [چنیں کہ کیا VPN سے گزرے](whole-computer.ur.md)۔
3. Windows میں Settings → Network & internet → Mobile hotspot (ترتیبات → نیٹ ورک اور انٹرنیٹ → موبائل ہاٹ اسپاٹ) کھولیں۔ شیئر کرنے والا انٹرنیٹ کنکشن چنیں، Wi-Fi منتخب کریں، نیٹ ورک کا نام اور پاس ورڈ نوٹ کریں اور Mobile hotspot آن کریں۔
4. Xbox پر Xbox بٹن دبائیں، Profile & system → Settings → General → Network settings کھولیں اور اس Windows Wi-Fi نیٹ ورک سے جڑیں۔

کچھ Windows ورژن میں Mobile hotspot VPN ٹنل کے بجائے براہ راست Wi-Fi یا Ethernet ایڈاپٹر شیئر کر دیتا ہے۔ جانچ لیں کہ آیا Xbox اسٹور یا ایپس کو VPN والا ملک نظر آتا ہے؛ اگر Xbox پر اب بھی آپ کا عام پتہ یا علاقہ نظر آئے تو نیچے Ethernet کیبل یا روٹر کا طریقہ استعمال کریں۔

<a id="ethernet-cable-from-a-windows-computer"></a>

## Windows کمپیوٹر سے Ethernet کیبل

1. Xbox کو Ethernet کیبل سے Windows کمپیوٹر کے ساتھ جوڑیں۔ Proxy Workbench میں **Entire computer** (پورا کمپیوٹر) آن رہنے دیں۔
2. Windows پر Win+R دبائیں، `ncpa.cpl` لکھیں اور Enter دبائیں۔ فعال VPN نیٹ ورک ایڈاپٹر کی Properties کھولیں، Sharing ٹیب پر جائیں، دوسرے نیٹ ورک صارفین کو اس کمپیوٹر کے انٹرنیٹ کنکشن سے جڑنے کی اجازت دیں اور Xbox سے جڑا ہوا Ethernet ایڈاپٹر منتخب کریں۔
3. Xbox پر Profile & system → Settings → General → Network settings → Advanced settings کھولیں۔ IP settings اور DNS settings کو Automatic پر ہی رہنے دیں۔

## روٹر

Xbox کے لیے یہ سب سے قابل اعتماد طریقہ ہے، اور کمپیوٹر بند بھی رہ سکتا ہے۔ آپ کو [اپنا سرور](i-have-a-key.ur.md) چاہیے۔ Proxy Workbench میں **All ways and settings → Connect a phone, a TV, a console or a router** (تمام طریقے اور ترتیبات → فون، ٹی وی، کنسول یا روٹر جوڑیں) → **Router** (روٹر) کھولیں اور WireGuard یا OpenClash کے لیے فائل محفوظ کریں۔ دیکھیں [ٹی وی، کنسول یا روٹر](tv-console-router.ur.md) اور [روٹر سیٹ اپ](../phone/other-devices.md#router)۔

اگر آپ کے پاس Docker کے ساتھ ایک ہمیشہ چالو Linux کمپیوٹر ہے جو روٹر سے Ethernet کیبل کے ذریعے جڑا ہو، تو آپ [پورے گھر کے لیے VPN](home-gateway.ur.md) بھی استعمال کر سکتے ہیں: روٹر بدلے بغیر Xbox کا IP، Gateway اور DNS اس کنٹینر کی طرف موڑ دیں۔ آن لائن گیمز اور UDP وائس چیٹ کے لیے آپ کا اپنا سرور پھر بھی مفت سرور سے بہتر ہے۔

## Xbox Cloud Gaming

[Microsoft کی شرائط](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming) کے مطابق کلاؤڈ گیمنگ کے لیے Ethernet یا 5 GHz Wi-Fi پر کم از کم 20 Mbps ڈاؤن لوڈ رفتار (1080p کے لیے 18 Mbps تک اور 1440p کے لیے 30 Mbps تک)، کم تاخیر اور کم پیکٹ لاس چاہیے۔ کمپیوٹر پر [رفتار اور پتہ](check-connection.ur.md) جانچیں؛ Android پر **مزید → گیم اور کال** اور **مزید → رفتار اور پتہ** کھولیں ([Android](phone-android.ur.md))۔ مفت سرور شاذ ہی مسلسل رفتار رکھ پاتے ہیں؛ [آپ کا اپنا سرور](i-have-a-key.ur.md) استعمال کریں۔

## کیسے دیکھیں کہ کام کر رہا ہے

Xbox پر Test network connection چلائیں اور اسٹور یا کوئی ویڈیو ایپ کھولیں: اسے VPN والا ملک دکھائی دینا چاہیے۔

## کیا گزرتا ہے اور واپس کیسے جائیں

- Windows ٹنل یا روٹر کے ذریعے اسٹور، ویڈیو اور ڈاؤن لوڈ VPN استعمال کرتے ہیں؛ آن لائن گیمز اور UDP وائس روٹر پر آپ کے اپنے سرور کے ساتھ سب سے اچھے چلتے ہیں۔
- کام ختم ہونے پر Windows پر Mobile hotspot یا انٹرنیٹ شیئرنگ بند کر دیں اور Xbox کو دوبارہ گھر کے Wi-Fi سے جوڑ دیں۔

## کام نہ کرے تو

- **Xbox کو آپ کا عام پتہ نظر آتا ہے۔** Windows Mobile hotspot نے VPN چھوڑ دیا: Ethernet کیبل شیئرنگ یا روٹر استعمال کریں۔
- **آن لائن گیم یا وائس چیٹ ناکام ہوتی ہے۔** عموماً مفت سرور پر UDP یا NAT کا مسئلہ ہوتا ہے: دوسرا سرور یا روٹر پر آپ کا اپنا سرور آزمائیں۔
- **کیبل نکالنے کے بعد انٹرنیٹ نہیں چلتا۔** خودکار IP اور DNS کے ساتھ Xbox کو گھر کے Wi-Fi سے دوبارہ جوڑیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا منصوبے کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
