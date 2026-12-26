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

- **یہ کیا کر سکتا ہے:** ہاتھ سے یا `.mobileconfig` پروفائل کے ذریعے شامل کیے گئے **آپ کے اپنے IKEv2 سرور** (مثلاً strongSwan) سے کنیکٹ ہو سکتا ہے، جدید انکرپشن (جیسے AES-256-GCM اور SHA2-256)، صارف نام اور پاس ورڈ (EAP)، سرٹیفکیٹ یا مشترکہ خفیہ کلید، MOBIKE اور On-Demand اصولوں کے ساتھ۔ iPhone انکرپٹڈ DNS (`proxy-workbench unblock share --dns`) کے لیے `.mobileconfig` پروفائل بھی قبول کرتا ہے، مگر صرف DNS کوئی VPN نہیں ہے۔
- **یہ کیا نہیں کر سکتا:** Apple کا اندرونی کلائنٹ `VLESS`، `VMess`، `Trojan`، `Shadowsocks`، `Hysteria 2`، `TUIC` یا `WireGuard` سپورٹ نہیں کرتا۔ کھلی سرور فہرستیں اندرونی VPN ترتیبات سے کنیکٹ نہیں ہو سکتیں۔ Proxy Workbench کا اپنا سرور سیٹ اپ IKEv2 کے بجائے Mihomo انسٹال کرتا ہے، اس لیے ایپ تیار `.mobileconfig` VPN پروفائل نہیں بناتی۔ IKEv2 میں ٹریفک چھپانے کی سہولت بھی نہیں ہوتی اور VPN پروٹوکول فلٹر کرنے والے نیٹ ورکس پر یہ آسانی سے بلاک ہو جاتا ہے۔

1. اگر آپ کے پاس پہلے سے اپنا IKEv2 سرور ہے تو **Settings → General → VPN & Device Management → VPN → Add VPN Configuration** کھولیں، **IKEv2** چنیں، Server، Remote ID، Local ID اور اپنا لاگ اِن یا سرٹیفکیٹ درج کریں، پھر اسے آن کریں۔
2. اگر آپ کا IKEv2 سرور `.mobileconfig` فائل دیتا ہے تو اسے **Safari** میں کھولیں (دوسرے براؤزر صرف فائل محفوظ کرتے ہیں)، **Allow** پر ٹیپ کریں، اور 8 منٹ کے اندر **Settings → Profile Downloaded → Install** کھولیں ([Apple](https://support.apple.com/102400))۔
3. کمپیوٹر کے بغیر iPhone پر ہماری کھلی سرور فہرست یا کوئی VLESS، Trojan، Shadowsocks یا WireGuard کلید استعمال کرنے کے لیے App Store کی ایک مفت ایپ انسٹال کریں: دیکھیں [آپ کا iPhone: ایک موزوں طریقہ](iphone.ur.md) اور [iPhone کے لیے پانچ مفت ایپس](iphone-apps.ur.md)۔
4. اگر آپ ایپس انسٹال نہیں کر سکتے اور اسی Wi-Fi پر کمپیوٹر موجود ہے تو ایک سطر والا Wi-Fi پراکسی یا انکرپٹڈ DNS پروفائل استعمال کریں: دیکھیں [انکرپٹڈ DNS اور Wi-Fi پراکسی](iphone-dns-proxy.ur.md)۔

## اگر کام نہ کرے

- **اندرونی IKEv2 Connecting پر رکا رہتا ہے یا ٹوٹ جاتا ہے۔** ہو سکتا ہے نیٹ ورک IKEv2 (UDP 500/4500) بلاک کرتا ہو، یا سرور پرانے سائفر استعمال کر رہا ہو جنہیں نئے iOS ورژن قبول نہیں کرتے۔ [Hiddify یا Karing](iphone.ur.md) میں کسی چھپائے گئے پروٹوکول پر جائیں۔
- **ڈاؤن لوڈ کی گئی `.mobileconfig` غائب ہو گئی۔** اسے 8 منٹ کے اندر **Settings → Profile Downloaded** میں انسٹال کریں۔ پرانی پروفائلز **Settings → General → VPN & Device Management** سے ہٹا دیں۔
- **یقین نہیں کہ آپ کے iPhone کے لیے کون سا طریقہ بہتر ہے۔** [آپ کا iPhone: ایک موزوں طریقہ](iphone.ur.md) میں تین مختصر سوالوں کے جواب دیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کو لکھیں۔
