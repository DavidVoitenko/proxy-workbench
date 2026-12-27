---
layout: guide
lang: ur
title: "دوست کے ساتھ Minecraft کھیلیں"
description: "کمپیوٹر آن رکھیں۔ HOST کی جگہ باہر سے قابل رسائی پتہ لکھیں۔ پیش منظر کوئی پورٹ نہیں کھولتا۔ CGNAT میں ریلے کی ضرورت پڑ سکتی ہے۔"
entrance: open
order: 34.5
---

# دوست کے ساتھ Minecraft کھیلیں

[English](minecraft-with-friend.md)

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## 1. WireGuard · UDP 51820

کمپیوٹر آن رکھیں۔ HOST کی جگہ باہر سے قابل رسائی پتہ لکھیں۔ پیش منظر کوئی پورٹ نہیں کھولتا۔ CGNAT میں ریلے کی ضرورت پڑ سکتی ہے۔

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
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

[Minecraft سرور VPN یا پراکسی قبول نہیں کرتا](minecraft.ur.md) · [سفر میں گھر کا انٹرنیٹ](home-exit.ur.md)

کچھ کام نہیں کر رہا؟ AI سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کی ٹیم کو لکھیں۔
