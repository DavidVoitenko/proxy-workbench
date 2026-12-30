---
layout: guide
lang: ur
title: "گھر کے کمپیوٹر تک دور سے رسائی"
description: "کمپیوٹر آن رکھیں۔ HOST کی جگہ باہر سے قابل رسائی پتہ لکھیں۔ پیش منظر کوئی پورٹ نہیں کھولتا۔ CGNAT میں ریلے کی ضرورت پڑ سکتی ہے۔"
entrance: open
order: 34.4
---

# گھر کے کمپیوٹر تک دور سے رسائی

[English](home-pc-remote.md)

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## 1. WireGuard · UDP 51820

کمپیوٹر آن رکھیں۔ HOST کی جگہ باہر سے قابل رسائی پتہ لکھیں۔ پیش منظر کوئی پورٹ نہیں کھولتا۔ CGNAT میں ریلے کی ضرورت پڑ سکتی ہے۔

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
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

[سفر میں گھر کا انٹرنیٹ](home-exit.ur.md) · [دوست کے ساتھ Minecraft کھیلیں](minecraft-with-friend.ur.md)

کچھ کام نہیں کر رہا؟ AI سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کی ٹیم کو لکھیں۔
