---
layout: guide
lang: ur
title: "iPhone کا اندرونی VPN: یہ کیا کر سکتا ہے اور کیا نہیں"
description: "iPhone کی Settings آپ کے اپنے IKEv2 سرور کو کیوں سپورٹ کرتی ہیں مگر VLESS، WireGuard یا کھلی فہرستوں کو نہیں۔"
entrance: open
order: 14.9
---

# iPhone کا اندرونی VPN: یہ کیا کر سکتا ہے اور کیا نہیں

[English](iphone-built-in-vpn.md)

آپ App Store سے کوئی ایپ انسٹال کیے بغیر صرف Apple کی اندرونی **Settings → VPN** یا کسی `.mobileconfig` پروفائل سے iPhone پر VPN استعمال کرنا چاہتے ہیں۔

## VPN Gate

یہ سرور اجنبی لوگ چلاتے ہیں۔ وہ ویب سائٹس کے پتے دیکھ اور محفوظ کر سکتے ہیں۔ L2TP/IPsec پرانی خفیہ کاری اور ایسی مشترکہ کلید استعمال کرتا ہے جو سب کو معلوم ہے۔

[ایپ اور App Store کے بغیر](https://proxyworkbench.com/iphone.ur.html#builtin) · آخری جانچ دیکھیں

تاریخ دیکھیں۔ فہرست خود بخود تازہ نہیں ہوتی۔ Safari میں پروفائل ڈاؤن لوڈ کر کے کھولیں اور اجازت دیں۔ سیٹنگز میں ڈاؤن لوڈ کردہ پروفائل کھولیں۔ اس پر دستخط نہیں ہیں۔ انسٹال کرنے سے پہلے دیکھیں کہ صرف VPN Gate کنکشن ہوں، کوئی سرٹیفکیٹ یا ڈیوائس مینجمنٹ نہ ہو۔

جنرل ← VPN اور ڈیوائس مینجمنٹ ← VPN میں سرور منتخب کر کے VPN آن کریں۔ رابطہ ٹوٹنے پر ڈیٹا VPN کے بغیر جا سکتا ہے۔ دوسرا سرور خود منتخب کریں۔ تمام کنکشن ہٹانے کے لیے Proxy Workbench · VPN Gate کھولیں اور پروفائل ہٹائیں پر ٹیپ کریں۔

[VPN Gate](https://www.vpngate.net/en/) پر L2TP/IPsec سرور منتخب کریں اور اسے چلانے والے کی شرائط پڑھیں۔ VPN کی فہرست میں L2TP کنفیگریشن شامل کریں۔ سرور کا پتہ اور [لاگ اِن کی تفصیل](https://www.vpngate.net/en/howto_l2tp.aspx) درج کریں۔ منتخب کریں کہ تمام ڈیٹا VPN سے بھیجنا ہے یا نہیں، پھر سیٹنگز محفوظ کریں۔

## IKEv2

[Apple آلات کے لیے اپنا IKEv2 سرور](iphone-own-server.ur.md)

**فون اور دیگر آلات ← iPhone اور Apple TV ← بلٹ اِن VPN**

اپنے سرور کے لیے ہم بلٹ اِن VPN تجویز کرتے ہیں۔ سیٹ اپ کے بعد اس کمپیوٹر کی ضرورت نہیں رہتی۔ صرف اپنے سرور کا پروفائل استعمال کریں۔ تنصیب سے پہلے پتہ اور سرٹیفکیٹ جانچیں۔ XML فارمیٹ میں 256 KB تک کا IKEv2 پروفائل منتخب کریں۔

**QR کوڈ دکھائیں** · گھر کے نیٹ ورک پر 5 منٹ میں ایک بار ڈاؤن لوڈ۔ کوڈ کسی کو نہ دکھائیں۔ اسی نیٹ ورک پر اسے Safari میں کھولیں۔ اگر تنبیہ نظر آئے تو پتہ اور سرٹیفکیٹ کا فنگر پرنٹ ملائیں۔ ڈاؤن لوڈ کی اجازت دیں۔ 8 منٹ کے اندر Settings → Profile Downloaded → Install کھولیں۔

**ڈاؤن لوڈ منسوخ کریں** · [sing-box](iphone-auto-switch.ur.md)

- **یہ کیا کر سکتا ہے:** ہاتھ سے یا `.mobileconfig` پروفائل کے ذریعے شامل کیے گئے **آپ کے اپنے IKEv2 سرور** (مثلاً strongSwan) سے کنیکٹ ہو سکتا ہے، جدید انکرپشن (جیسے AES-256-GCM اور SHA2-256)، صارف نام اور پاس ورڈ (EAP)، سرٹیفکیٹ یا مشترکہ خفیہ کلید، MOBIKE اور On-Demand اصولوں کے ساتھ۔ iPhone انکرپٹڈ DNS (`proxy-workbench unblock share --dns`) کے لیے `.mobileconfig` پروفائل بھی قبول کرتا ہے، مگر صرف DNS کوئی VPN نہیں ہے۔
- **یہ کیا نہیں کر سکتا:** Apple کا اندرونی کلائنٹ `VLESS`، `VMess`، `Trojan`، `Shadowsocks`، `Hysteria 2`، `TUIC` یا `WireGuard` سپورٹ نہیں کرتا۔

1. اگر آپ کے پاس پہلے سے اپنا IKEv2 سرور ہے تو **Settings → General → VPN & Device Management → VPN → Add VPN Configuration** کھولیں، **IKEv2** چنیں، Server، Remote ID، Local ID اور اپنا لاگ اِن یا سرٹیفکیٹ درج کریں، پھر اسے آن کریں۔
2. اگر آپ کا IKEv2 سرور `.mobileconfig` فائل دیتا ہے تو اسے **Safari** میں کھولیں (دوسرے براؤزر صرف فائل محفوظ کرتے ہیں)، **Allow** پر ٹیپ کریں، اور 8 منٹ کے اندر **Settings → Profile Downloaded → Install** کھولیں ([Apple](https://support.apple.com/102400))۔
3. کمپیوٹر کے بغیر iPhone پر ہماری کھلی سرور فہرست یا کوئی VLESS، Trojan، Shadowsocks یا WireGuard کلید استعمال کرنے کے لیے App Store کی ایک مفت ایپ انسٹال کریں: دیکھیں [آپ کا iPhone: ایک موزوں طریقہ](iphone.ur.md) اور [iPhone کے لیے پانچ مفت ایپس](iphone-apps.ur.md)۔
4. اگر آپ ایپس انسٹال نہیں کر سکتے اور اسی Wi-Fi پر کمپیوٹر موجود ہے تو ایک سطر والا Wi-Fi پراکسی یا انکرپٹڈ DNS پروفائل استعمال کریں: دیکھیں [انکرپٹڈ DNS اور Wi-Fi پراکسی](iphone-dns-proxy.ur.md)۔

## اگر کام نہ کرے

- **اندرونی IKEv2 Connecting پر رکا رہتا ہے یا ٹوٹ جاتا ہے۔** ہو سکتا ہے نیٹ ورک IKEv2 (UDP 500/4500) بلاک کرتا ہو، یا سرور پرانے سائفر استعمال کر رہا ہو جنہیں نئے iOS ورژن قبول نہیں کرتے۔ [Hiddify یا Karing](iphone.ur.md) میں کسی چھپائے گئے پروٹوکول پر جائیں۔
- **ڈاؤن لوڈ کی گئی `.mobileconfig` غائب ہو گئی۔** اسے 8 منٹ کے اندر **Settings → Profile Downloaded** میں انسٹال کریں۔ پرانی پروفائلز **Settings → General → VPN & Device Management** سے ہٹا دیں۔
- **یقین نہیں کہ آپ کے iPhone کے لیے کون سا طریقہ بہتر ہے۔** [آپ کا iPhone: ایک موزوں طریقہ](iphone.ur.md) میں تین مختصر سوالوں کے جواب دیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کو لکھیں۔
