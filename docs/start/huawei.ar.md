---
layout: guide
lang: ar
title: "VPN على هاتف أو جهاز لوحي Huawei"
description: "تحقّق مما إذا كان جهاز Huawei يعمل بـ EMUI أو HarmonyOS 2 إلى 4 أم HarmonyOS NEXT (5+) لتثبيت Workbench VPN أو استخدام بروكسي."
entrance: open
order: 2.3
---

# VPN على هاتف أو جهاز لوحي Huawei

[English](huawei.md)

تريد تثبيت Workbench VPN على جهاز Huawei، وليس واضحًا إن كان ملف `.apk` سيتثبّت أم أنك تحتاج إلى بروكسي من كمبيوتر بدلًا من ذلك.

## تحقّق من توافق Android

افحص الإعدادات ← حول الهاتف (انظر [دعم Huawei](https://consumer.huawei.com/en/support/) و[مطورو Huawei](https://developer.huawei.com/consumer/en/)):

| إصدار النظام | هل يشغّل Workbench VPN؟ | ما العمل |
| --- | --- | --- |
| EMUI 10 إلى 14 | إذا كان الجهاز يدعم Android 10 أو أحدث | ثبّت Workbench VPN مباشرة أدناه |
| HarmonyOS 2 إلى 4 مع دعم تطبيقات Android | إذا كان الجهاز يدعم Android 10 أو أحدث | ثبّت Workbench VPN مباشرة أدناه |
| EMUI 9 أو أقدم (Android 9 أو أقدم) | لا | استخدم بروكسي Wi-Fi من [كمبيوتر](tv-console-router.ar.md#old-phone) أو [هاتف آخر](share-from-phone.ar.md) |
| HarmonyOS NEXT / HarmonyOS 5+ | لا | لا يشغّل ملفات Android بصيغة `.apk`، استخدم بروكسي من [كمبيوتر](tv-console-router.ar.md) أو [هاتف آخر](share-from-phone.ar.md) أو [موجّه](home-router.ar.md) |

## التثبيت على EMUI 10+ أو HarmonyOS 2 إلى 4 (Android)

1. افتح [صفحة التنزيل](https://proxyworkbench.com/download.ar.html#android) ونزّل ملف `ARM64` بصيغة `.apk`.
2. افتح الإعدادات ← الأمان (أو الأمان والخصوصية) ← مزيد من الإعدادات ← تثبيت التطبيقات من مصادر خارجية، واسمح لمتصفحك.
3. افتح ملف `.apk` الذي نزّلته. إذا حذّرك HarmonyOS App Guard من أن التطبيق ليس من AppGallery، فتابع فقط إذا كنت قد نزّلته من صفحتنا الرسمية وتحققت من SHA-256.
4. افتح Workbench VPN، واضغط **ابدأ**، ثم **اتصال**، ووافق على طلب VPN.
5. أوقف إذن المصادر الخارجية من الخطوة 2. ويمكنك أيضًا فتح الإعدادات ← البطارية ← تشغيل التطبيقات، والعثور على Workbench VPN، وإيقاف الإدارة تلقائيًا، وإبقاء التشغيل في الخلفية مفعّلًا حتى لا يغلق الهاتف VPN.

الخوادم المجانية ملك لغرباء يمكنهم رؤية المواقع التي تزورها. تجنّب المصرف وكلمات المرور عليها ([هل هو آمن؟](is-it-safe.ar.md)).

## إذا لم يعمل

- الملف لا يُفتح أو يظهر أنه غير متوافق. قد يعمل جهازك بنظام HarmonyOS NEXT (5+) أو EMUI 9 أو أقدم. استخدم بروكسي Wi-Fi من [كمبيوتر](tv-console-router.ar.md) أو [هاتف Android](share-from-phone.ar.md)، أو [موجّهًا مع خادمك الخاص](home-router.ar.md).
- يبلّغ النظام عن برنامج ضار أو فيروس. توقف فورًا ولا تتجاوز التحذير، وتحقّق من SHA-256 للملف في صفحة التنزيل.
- ينقطع VPN عند إطفاء الشاشة. تحقّق من إعداد البطارية «تشغيل التطبيقات» من الخطوة 5.

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
