---
layout: guide
lang: ar
title: "VPN على Chromebook: بروكسي أو تطبيق Android"
description: "وصّل جهاز Chromebook عبر بروكسي من الهاتف أو الكمبيوتر، أو ثبّت Workbench VPN عبر Linux وADB على جهاز غير مُدار."
entrance: open
order: 3.6
---

# VPN على Chromebook: بروكسي أو تطبيق Android

[English](chromebook.md)

تريد استخدام VPN على Chromebook، لكن نظام ChromeOS لا يثبّت ملفات `.apk` بمجرد الضغط عليها مثل هاتف Android.

## أبسط طريقة: بروكسي من هاتف أو كمبيوتر

لا تحتاج إلى Linux أو خيارات المطور ([إعدادات Wi-Fi في ChromeOS](https://support.google.com/chromebook/answer/1047420)):

1. ابدأ المشاركة من [هاتف Android](share-from-phone.ar.md) أو من [كمبيوتر](tv-console-router.ar.md) على شبكة Wi-Fi نفسها (ليست شبكة ضيوف).
2. على Chromebook، انقر الوقت في الأسفل على اليمين ← الإعدادات ← الشبكة ← Wi-Fi ← اسم شبكتك.
3. وسّع Proxy، واختر Manual proxy configuration (ضبط البروكسي يدويًا) وشغّل Use the same proxy for all protocols (استخدام البروكسي نفسه لكل البروتوكولات)، أو الصق رابط `/proxy.pac` إذا ظهر.
4. أدخل **العنوان** و**المنفذ** الظاهرين على هاتف Android أو الكمبيوتر، واترك اسم المستخدم وكلمة المرور فارغين.
5. افتح موقعًا واضغط **سماح** على هاتف Android أو **Yes, allow** (نعم، اسمح) على الكمبيوتر.

عندما تنتهي، أعد Proxy إلى Direct internet connection (اتصال إنترنت مباشر)، وإلا سيفقد جهاز Chromebook الاتصال بالإنترنت. ولا تمر عبر البروكسي إلا التطبيقات التي تستخدمه.

## ثبّت تطبيق Android عبر Linux وADB

على جهاز Chromebook شخصي (غير مُدار) يدعم [تطبيقات Android](https://support.google.com/chromebook/answer/7021273) و[Linux](https://support.google.com/chromebook/answer/9145439)، يمكنك تثبيت Workbench VPN عبر [تصحيح أخطاء ADB](https://chromeos.dev/en/android-environment/deploying-apps):

قبل تفعيل ADB، انسخ ملفاتك المحلية احتياطيًا. قد يتطلب إيقافه لاحقًا إعادة ضبط المصنع (Powerwash).

1. افتح الإعدادات ← المطورون ← بيئة تطوير Linux واختر تشغيل.
2. تحت بيئة تطوير Linux، افتح تطوير تطبيقات Android وشغّل تصحيح أخطاء ADB. سيعيد جهاز Chromebook التشغيل.
3. نزّل ملف `.apk` من [صفحة التنزيل](https://proxyworkbench.com/download.ar.html#android): اختر `x86-64` لأجهزة Chromebook بمعالج Intel/AMD، أو `ARM64` لمعالج ARM. احفظه في ملفات Linux.
4. في طرفية Linux، ثبّت حزمة `adb` إذا لزم الأمر. شغّل `adb connect arc`، ووافق على الرسالة، ثم شغّل `adb install filename.apk`.
5. افتح Workbench VPN من مشغّل التطبيقات، واضغط **ابدأ** و**اتصال**.

غالبًا ما تمنع أجهزة Chromebook الخاصة بالمدارس أو العمل تغيير البروكسي وتفعيل ADB معًا.

## إذا لم يعمل

- خيار ADB مفقود أو باهت. تعطّل أجهزة المدارس أو العمل المُدارة خيار ADB المحلي. استخدم طريقة البروكسي إن كانت مسموحة، أو [جهاز راوتر بخادمك الخاص](home-router.ar.md).
- يفشل تثبيت التطبيق. تأكد من مطابقة الملف للمعالج (`x86-64` أو `ARM64`).
- ملاحظة خصوصية. لا تُدخل كلمات المرور ولا تفتح المواقع المصرفية عبر خوادم مجانية يديرها غرباء ([هل هو آمن؟](is-it-safe.ar.md)).

هل هناك شيء لا يعمل؟ اسأل مساعدًا بالذكاء الاصطناعي أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
