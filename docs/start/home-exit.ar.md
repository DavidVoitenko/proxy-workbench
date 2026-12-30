---
layout: guide
lang: ar
title: "استخدام إنترنت المنزل أثناء السفر"
description: "اترك الحاسوب يعمل واستبدل HOST بعنوان يمكن الوصول إليه من الخارج. المعاينة لا تفتح أي منفذ. قد تحتاج إلى وسيط خلف CGNAT."
entrance: open
order: 34.3
---

# استخدام إنترنت المنزل أثناء السفر

[English](home-exit.md)

يمر IPv4 عبر المنزل وقد يخرج IPv6 مباشرة. اضبط التوجيه وNAT وDNS في المنزل.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

اترك الحاسوب يعمل واستبدل HOST بعنوان يمكن الوصول إليه من الخارج. المعاينة لا تفتح أي منفذ. قد تحتاج إلى وسيط خلف CGNAT.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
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

[VPN للمنزل كله: جهاز الألعاب والتلفاز وiPhone](home-gateway.ar.md) · [إعداد خادمك الخاص](own-server.ar.md)

هل واجهت مشكلة؟ اسأل مساعدًا بالذكاء الاصطناعي أو راسل فريق المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
