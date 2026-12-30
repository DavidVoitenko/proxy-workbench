---
layout: guide
lang: ar
title: "VPN على جهاز Amazon Fire اللوحي"
description: "تحقق مما إذا كان جهاز Fire اللوحي يعمل بنظام Fire OS 7 أو إصدار أقدم، ثم ثبّت Workbench VPN أو استخدم بروكسي Wi-Fi."
entrance: open
order: 3.7
---

# VPN على جهاز Amazon Fire اللوحي

[English](amazon-fire-tablet.md)

لا تتضمن أجهزة Amazon Fire اللوحية متجر Google Play، كما أن الإصدارات القديمة من Fire OS أقدم من اللازم لتشغيل Workbench VPN (تطبيق Android).

## تحقق من إصدار Fire OS لديك

افتح **Settings → Device Options → System Updates** لمعرفة إصدار Fire OS لديك (راجع [قائمة طرازات أجهزة Amazon اللوحية](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (مبني على Android 11، واجهة API 30) يفي بمتطلب إصدار Android. ومن الأمثلة عليه Fire 7 (الجيل 12، 2022) وFire HD 8 (الجيل 12، 2022 و2024) وFire HD 10 (الجيل 13، 2023) وFire Max 11 (الجيل 13، 2023).
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (مبني على Android 9) مناسب أيضًا.
- Fire OS 6 (مبني على Android 7.1) أو أقدم: يتطلب Workbench VPN نظام Android 8 أو أحدث ولن يتثبت. استخدم بروكسي Wi-Fi من [هاتف](share-from-phone.ar.md) أو [كمبيوتر](tv-console-router.ar.md#old-phone)، أو استخدم [موجّهًا](home-router.ar.md).

## ثبّت تطبيق Android على Fire OS 7+

1. افتح متصفح Silk على الجهاز اللوحي، وانتقل إلى [صفحة التنزيل](https://proxyworkbench.com/download.ar.html#android) ونزّل ملف `ARM64` `.apk`. إذا رفض التثبيت، فجرّب `ARMv7`.
2. افتح **Settings → Security & Privacy → Apps from Unknown Sources** (أو Install unknown apps).
3. اسمح لمتصفح Silk (أو لتطبيق Files الذي ستفتح به ملف `.apk`) بتثبيت التطبيقات.
4. افتح ملف `.apk` الذي نزّلته واضغط **Install**.
5. ارجع إلى الإعداد نفسه في الخطوة 2 وأوقف هذا الإذن مجددًا.
6. افتح Workbench VPN، واضغط **ابدأ**، ثم **اتصال**، ووافق على طلب VPN.

الخوادم المجانية مملوكة لأشخاص غرباء يمكنهم رؤية المواقع التي تزورها. لا تستخدمها للمواقع المصرفية أو لكلمات المرور ([ما مدى أمانه؟](is-it-safe.ar.md)).

## إذا لم يعمل

- **«There was a problem parsing the package.»** (حدثت مشكلة أثناء تحليل الحزمة.) غالبًا ما يعمل الجهاز بنظام Fire OS 6 أو أقدم (Android 7.1 أو أقدم)، أو أن التنزيل غير مكتمل. احذف الملف وتحقق أولًا من إصدار Fire OS.
- خطأ عدم تطابق المعالج. جرّب ملف `ARMv7` `.apk` من صفحة التنزيل نفسها.
- تحذير من مطوّر غير معروف. هذا أمر طبيعي خارج متجر Amazon Appstore. إذا أشار التحذير إلى برمجيات ضارة أو فيروس، فتوقف ولا تعطّل فحوصات الأمان.
- هل تحتاج إلى خيار آخر؟ شارك VPN عبر بروكسي Wi-Fi من [كمبيوتر](tv-console-router.ar.md#old-phone) أو [هاتف Android](share-from-phone.ar.md).

هل هناك شيء لا يعمل؟ اسأل مساعدًا بالذكاء الاصطناعي أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
