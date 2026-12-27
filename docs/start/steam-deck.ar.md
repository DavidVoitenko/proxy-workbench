---
layout: guide
lang: ar
title: "Steam Deck: التحديث الأول وVPN في Gaming Mode"
description: "حدّث جهاز Steam Deck جديدًا عبر شبكة VPN وحافظ على تشغيل WireGuard VPN في Gaming Mode من دون تعديل SteamOS."
entrance: open
order: 19.5
---

# Steam Deck: التحديث الأول وVPN في Gaming Mode

[English](steam-deck.md)

لا يستطيع جهاز Steam Deck جديد تنزيل تحديثه الأول على شبكة مقيدة، أو ينقطع VPN عند العودة إلى Gaming Mode.

## التشغيل والتحديث الأول

لا تحتوي شاشة الإعداد الأول على حقل بروكسي، ونقطة اتصال Android العادية تتجاوز VPN. وصّل Steam Deck بشبكة تحمل VPN بالفعل:

- [موجّه مع خادمك الخاص](home-router.ar.md)، أو [بوابة منزلية على Linux](home-gateway.ar.md).
- كمبيوتر Windows يشغّل Proxy Workbench مع تفعيل **Entire computer** (الكمبيوتر بالكامل) وإعداد مشاركة الإنترنت لنقطة الاتصال (راجع [Xbox](xbox.ar.md)).

وفقًا لـ [دليل Valve](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28)، تُشحن طرازات LCD في وضع حفظ البطارية: وصّل الشاحن لفترة وجيزة قبل تشغيل الجهاز.

## VPN في Gaming Mode

إضافة ملف WireGuard في Desktop Mode تحفظه داخل NetworkManager من دون تعديل ملفات نظام SteamOS للقراءة فقط ([الأسئلة الشائعة عن سطح مكتب Steam Deck](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)):

1. اضغط STEAM ← Power ← Switch to Desktop (تحرّك لوحة اللمس اليمنى المؤشر؛ ويفتح STEAM + X لوحة المفاتيح).
2. احفظ ملف `.conf` لـ WireGuard الخاص بـ [خادمك الخاص](i-have-a-key.ar.md) وانسخه إلى Steam Deck.
3. افتح System Settings ← Connections (أو Network) ← + ← Import VPN connection، واختر ملف `.conf` ثم احفظه.
4. انقر فوق Connect بجانب اتصال VPN الجديد وتأكد من فتح موقع في المتصفح.
5. انقر نقرًا مزدوجًا على Return to Gaming Mode على سطح المكتب. تأكد من أن VPN لا يزال نشطًا بعد تبديل الأوضاع. لا تفترض أنه سيستمر بعد وضع السكون أو إعادة التشغيل. لإيقافه، عد إلى Desktop Mode واقطع الاتصال.

من دون خادمك الخاص، يمكنك ضبط بروكسي HTTP/HTTPS يدوي في إعدادات الشبكة ضمن Desktop Mode باستخدام **العنوان** و**المنفذ** من [مشاركة VPN على Android](share-from-phone.ar.md) أو من كمبيوتر. لا تمر عبره سوى حركة TCP للتطبيقات التي تستخدم البروكسي. قد تكشف الألعاب عبر الإنترنت المعتمدة على UDP عنوانك.

## إذا لم يعمل

- اختفى VPN بعد السكون أو تحديث. انتقل إلى Desktop Mode وأعد توصيل ملف WireGuard المحفوظ. لا تثبّت أدوات VPN عبر `pacman`، لأن تحديثات SteamOS تمسح التغييرات على مستوى النظام.
- لا يوجد إنترنت بعد إيقاف المشاركة. أوقف البروكسي اليدوي في إعدادات الشبكة ضمن Desktop Mode.
- يتوقف التحديث الأول. جرّب محوّل Ethernet سلكيًا متصلًا بموجّه مع VPN، أو خادمًا أقرب.

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
