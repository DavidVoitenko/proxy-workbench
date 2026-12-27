---
layout: guide
lang: ur
title: "سفر میں گھر کا انٹرنیٹ"
description: "کمپیوٹر آن رکھیں۔ HOST کی جگہ باہر سے قابل رسائی پتہ لکھیں۔ پیش منظر کوئی پورٹ نہیں کھولتا۔ CGNAT میں ریلے کی ضرورت پڑ سکتی ہے۔"
entrance: open
order: 34.3
---

# سفر میں گھر کا انٹرنیٹ

[English](home-exit.md)

IPv4 گھر سے گزرتا ہے۔ IPv6 براہ راست جا سکتا ہے۔ گھر میں فارورڈنگ، NAT اور DNS ترتیب دیں۔

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

کمپیوٹر آن رکھیں۔ HOST کی جگہ باہر سے قابل رسائی پتہ لکھیں۔ پیش منظر کوئی پورٹ نہیں کھولتا۔ CGNAT میں ریلے کی ضرورت پڑ سکتی ہے۔

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
```

## 2. CODE → WireGuard

اسی کمپیوٹر پر دو منٹ کے اندر CODE کی جگہ تصدیقی کوڈ ڈالیں۔ جب دوسری کمانڈ ان پٹ کا انتظار کرے تو ایک بار استعمال ہونے والا دعوت نامہ درج کریں۔

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

دوسرے آلے کو صرف کلائنٹ پروفائل نجی طور پر بھیجیں۔ اگلا پروفائل گھر پر لگائیں۔ دونوں طرف WireGuard اور فائر وال ترتیب دیں۔ براہ راست رابطہ VPN سے باہر ہوتا ہے۔

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

ٹنل بند کریں۔ PEER_ID کی جگہ آلے کی شناخت لکھیں۔ رسائی واپس لینے یا مدت ختم ہونے پر گھر میں نیا پروفائل لگائیں۔

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[پورے گھر کے لیے VPN: کنسول، TV، iPhone](home-gateway.ur.md) · [اپنا سرور سیٹ اپ کریں](own-server.ur.md)

کچھ کام نہیں کر رہا؟ AI سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کی ٹیم کو لکھیں۔
