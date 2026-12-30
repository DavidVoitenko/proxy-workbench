---
layout: guide
lang: ar
title: "VPN لجهاز لوحي: Android وiPad"
description: "ثبّت Workbench VPN على جهاز لوحي بنظام Android (Android 10 أو أحدث) أو استخدم تطبيقًا مجانيًا من App Store مع قائمتنا المفتوحة على iPad."
entrance: open
order: 3.5
---

# VPN لجهاز لوحي: Android وiPad

[English](tablet.md)

نعم، يعمل على الأجهزة اللوحية. يشغّل الجهاز اللوحي بنظام Android (Android 10 أو أحدث) تطبيقنا المجاني **Workbench VPN** مباشرةً. أما iPad (iPadOS 15 أو أحدث) فيتصل عبر تطبيق مجاني من App Store باستخدام قائمة خوادمنا المفتوحة، أو عبر كمبيوتر أو هاتف Android.

**الزر الذي تحتاج إليه: اتصال**

## على جهاز لوحي بنظام Android

تحتاج إلى Android 10 أو أحدث ومن دون حساب.

1. على الجهاز اللوحي، افتح [صفحة التنزيل](https://proxyworkbench.com/download.ar.html#android) واضغط ملف Android (`.apk`). اختر `ARM64` أولًا؛ وإذا رفضه الجهاز، فاستخدم `ARMv7` (أو `x86-64` على Chromebook أو محاكٍ).
2. افتح الملف الذي تم تنزيله. اسمح للمتصفح بتثبيت التطبيقات عند الطلب، ثم اضغط **تثبيت**.
3. افتح **Workbench VPN**، واضغط **ابدأ**، ثم **اتصال**.
4. اختر **فهمت، اتصل** لتضمين الخوادم المجانية التي يديرها غرباء، أو **من دون خوادم يديرها غرباء** لتخطيها.
5. وافق على طلب إذن VPN في Android ([Google](https://support.google.com/android/answer/9089766)).
6. انتظر حتى يظهر **متصل**، ثم أوقف إذن تثبيت التطبيقات من مصادر غير معروفة لمتصفحك في إعدادات Android.

لحل أخطاء التثبيت على Android (بما في ذلك **Auto Blocker** في Samsung)، والتثبيت عبر USB والخيارات الإضافية، راجع [فتح المواقع المحجوبة على هاتف Android](phone-android.ar.md#does-not-install).

## على iPad

تطبيقنا غير متوفر في App Store. بدلًا من ذلك، ثبّت تطبيقًا مجانيًا من جهة خارجية (صُنع خارج هذا المشروع) وأضف قائمة خوادمنا المفتوحة التي تُفحص كل 3 ساعات:

1. ثبّت **Hiddify Proxy & VPN** من [App Store](https://apps.apple.com/app/id6596777532) (المطور Holistic Resilience، يتطلب iPadOS 15.5 أو أحدث). إذا لم يكن متاحًا في منطقتك، فثبّت **Karing** من [App Store](https://apps.apple.com/app/id6472431552) (المطور Supernova Nebula LLC، يتطلب iPadOS 15.0 أو أحدث).
2. افتح [صفحة الخوادم](https://proxyworkbench.com/servers.ar.html) على iPad ومرّر إلى **البلدان**.
3. في Hiddify، اضغط **Hiddify** في صف أي بلد غير بلدك، وأكّد **إضافة ملف شخصي؟** (Add profile?) ← **موافق** (OK)، ثم اضغط **انقر للاتصال** (Tap to connect). في Karing، اضغط **نسخ الرابط** واستورده كما هو موضح في [دليل iPhone وiPad](iphone-without-computer.ar.md#إذا-لم-يكن-hiddify-في-app-store-لديك).
4. اسمح بتكوين VPN عندما يطلب iPadOS ذلك ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)) وانتظر حتى يظهر **متصل** (Connected).

يمكنك أيضًا توصيل iPad [عبر كمبيوتر](phone-iphone.ar.md) أو [من هاتف Android](android-hotspot-vpn.ar.md).

## ما يجب معرفته

- تعود الخوادم المجانية إلى غرباء، ويمكن لمالكيها رؤية المواقع التي تفتحها. وهي مناسبة للمواقع والفيديو، لا لكلمات المرور أو المصارف أو المستندات. راجع [ما مدى أمانه؟](is-it-safe.ar.md).
- لنقل خوادمك الخاصة بين أجهزة Android، استخدم **المزيد ← النقل إلى هاتف آخر** (تعمل الميزة على الأجهزة اللوحية أيضًا).
- تظهر الخوادم المجانية وتختفي. للحصول على اتصال مستقر كل يوم، أضف [خادمك الخاص](i-have-a-key.ar.md) أو [بروكسيك الخاص](own-proxy.ar.md).

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
