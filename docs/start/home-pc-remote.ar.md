---
layout: guide
lang: ar
title: "الوصول إلى حاسوب المنزل"
description: "اترك الحاسوب يعمل واستبدل HOST بعنوان يمكن الوصول إليه من الخارج. المعاينة لا تفتح أي منفذ. قد تحتاج إلى وسيط خلف CGNAT."
entrance: open
order: 34.4
---

# الوصول إلى حاسوب المنزل

[English](home-pc-remote.md)

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## 1. WireGuard · UDP 51820

اترك الحاسوب يعمل واستبدل HOST بعنوان يمكن الوصول إليه من الخارج. المعاينة لا تفتح أي منفذ. قد تحتاج إلى وسيط خلف CGNAT.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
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

[استخدام إنترنت المنزل أثناء السفر](home-exit.ar.md) · [لعب Minecraft مع صديق](minecraft-with-friend.ar.md)

هل واجهت مشكلة؟ اسأل مساعدًا بالذكاء الاصطناعي أو راسل فريق المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
