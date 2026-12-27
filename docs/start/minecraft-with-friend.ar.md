---
layout: guide
lang: ar
title: "لعب Minecraft مع صديق"
description: "اترك الحاسوب يعمل واستبدل HOST بعنوان يمكن الوصول إليه من الخارج. المعاينة لا تفتح أي منفذ. قد تحتاج إلى وسيط خلف CGNAT."
entrance: open
order: 34.5
---

# لعب Minecraft مع صديق

[English](minecraft-with-friend.md)

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## 1. WireGuard · UDP 51820

اترك الحاسوب يعمل واستبدل HOST بعنوان يمكن الوصول إليه من الخارج. المعاينة لا تفتح أي منفذ. قد تحتاج إلى وسيط خلف CGNAT.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

على الحاسوب نفسه استبدل CODE برمز التأكيد خلال دقيقتين. أدخل الدعوة لمرة واحدة عند طلبها في الأمر الثاني.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

انقل ملف العميل وحده إلى الجهاز الآخر بسرية. طبّق الملف التالي في المنزل. اضبط WireGuard والجدار الناري على الطرفين. الاتصال مباشر خارج VPN.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

أوقف النفق واستبدل PEER_ID بمعرّف الجهاز. بعد الإلغاء أو انتهاء الصلاحية طبّق ملف المنزل الجديد.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[خادم Minecraft يرفض VPN أو البروكسي](minecraft.ar.md) · [استخدام إنترنت المنزل أثناء السفر](home-exit.ar.md)

هل واجهت مشكلة؟ اسأل مساعدًا بالذكاء الاصطناعي أو راسل فريق المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
