---
layout: guide
lang: ar
title: "VPN مجاني للتلفاز الذكي وأجهزة Android TV وTV Box"
description: "ثبّت Workbench VPN مباشرة على Android TV وGoogle TV وFire TV (Fire OS 8+)، أو تعرّف على الخيارات الصادقة لـ Samsung وLG وApple TV."
entrance: open
order: 65
---

# VPN مجاني للتلفاز الذكي وأجهزة Android TV وTV Box

[English](free-vpn-tv.md)

على أجهزة Android TV وGoogle TV (Android 10+) وFire TV (Fire OS 8+)، يمكنك تثبيت **Workbench VPN** مباشرة على التلفاز مجانًا ومن دون حساب. أما على Samsung (Tizen) وLG (webOS) وApple TV (tvOS) وRoku، فلا يمكن تثبيت تطبيقنا، لذا استخدم توصيل HDMI أو عكس الشاشة أو موجّهًا (راوتر) أو خيارًا آخر أدناه.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ar.html">تنزيل Proxy Workbench</a></p>

## كيف تثبّت التطبيق على Android TV أو Google TV أو Fire TV

1. تحقّق من نظام تلفازك في **الإعدادات ← حول** ([دليل العلامات التجارية](tv-brands.ar.md)). تحتاج إلى Android 10 أو أحدث، أو Fire OS 8 أو أحدث ([دليل Fire TV](fire-tv.ar.md)).
2. انقل ملف APK (`android-arm64.apk`، أو `android-armv7.apk` إذا رُفض) إلى التلفاز عبر متصفح التلفاز أو Downloader من [صفحة التنزيل](https://proxyworkbench.com/download.ar.html)، أو عبر ذاكرة USB، أو عبر **مشاركة عبر Wi-Fi** من هاتف Android ([التفاصيل](android-tv.ar.md)).
3. افتح خيارات المطوّر (اضغط OK سبع مرات على رقم الإصدار أو اسم الجهاز) واسمح بتثبيت التطبيقات غير المعروفة للمتصفح أو Downloader أو مدير الملفات.
4. ثبّت **Workbench VPN** وافتحه. يكون التركيز على **اتصال**: اضغط **OK**، واختر **فهمت، اتصل** أو **من دون خوادم يديرها غرباء**، ووافق على طلب إذن VPN في Android.
5. أوقف إذن التطبيقات غير المعروفة بعد ذلك. استخدم **المزيد ← التشغيل تلقائيًا** إذا أردت تشغيل VPN دائمًا بعد إعادة التشغيل.

الخوادم المجانية يديرها غرباء وقد تنقطع أثناء الفيديو: لا تسجّل الدخول إلى حسابات حساسة عبرها ([هل هو آمن؟](is-it-safe.ar.md)). لمشاهدة يومية مستقرة، يعمل [خادمك الخاص](own-server.ar.md) بشكل أفضل.

## هل يمكنني تثبيت التطبيق على Samsung أو LG أو Apple TV؟

لا. لا تستطيع طرازات المستهلكين من Samsung (Tizen) وLG (webOS) وApple TV (tvOS) وRoku وVIDAA وTitan OS تشغيل ملفات Android APK. استخدم كابل HDMI أو عكس الشاشة كاملة من كمبيوتر، أو موجّهًا (راوتر) مع [خادمك الخاص](tv-console-router.ar.md)، أو [البوابة المنزلية](home-gateway.ar.md) على Linux، أو تطبيق VPN مجانيًا من App Store على tvOS 17+ ([Samsung وLG](tv-samsung-lg.ar.md)، [Apple TV](apple-tv.ar.md)).

## أي ملف APK يناسب جهاز TV Box لدي؟

جرّب `android-arm64.apk` أولًا. إذا رفضه التلفاز أو الجهاز باعتباره غير متوافق، ثبّت `android-armv7.apk` من [صفحة التنزيل](https://proxyworkbench.com/download.ar.html#android) نفسها.

## هل يستخدم البث من مشغل الفيديو على الهاتف VPN الهاتف؟

غالبًا لا. يخبر زر Cast أو AirPlay داخل مشغل الفيديو التلفازَ بتحميل الفيديو مباشرة، متجاوزًا VPN الهاتف. اعكس الشاشة كاملة أو صِل كمبيوترًا عبر HDMI بدلًا من ذلك (بعض الخدمات المدفوعة تمنع عكس الشاشة).

## إذا لم يعمل

- **لا يتثبّت ملف APK.** تأكد من أن النظام Android 10 أو أحدث وجرّب `android-armv7.apk`.
- **لا يظهر طلب إذن VPN في Android.** تحذف بعض أجهزة TV Box نافذة VPN في النظام. استخدم كابل HDMI أو موجّهًا (راوتر) بدلًا من ذلك.
- **فقد التلفاز الإنترنت بعد إيقاف مشاركة البروكسي اليدوي.** أوقف البروكسي اليدوي في إعدادات شبكة التلفاز.
- **يتقطع الفيديو أو يتوقف على الخوادم المجانية.** بدّل إلى بلد آخر أو استخدم [خادمك الخاص](own-server.ar.md).

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
