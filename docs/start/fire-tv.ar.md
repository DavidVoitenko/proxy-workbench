---
layout: guide
lang: ar
title: "Fire TV Stick: ثبّت تطبيق VPN الخاص بنا"
description: "ثبّت Workbench VPN على جهاز Fire TV يعمل بنظام Fire OS 8 أو أحدث، واستخدمه بجهاز التحكم واحذفه."
entrance: open
order: 20.6
---

# Fire TV Stick: ثبّت تطبيق VPN الخاص بنا

[English](fire-tv.md)

**الزر الذي تحتاج إليه: اتصال**

## هل يناسب جهاز Fire TV لديّ

افتح Settings ← My Fire TV (أو Device & Software) ← About وابحث عن إصدار النظام.

- **Fire OS 8 أو أحدث:** يمكن تثبيت التطبيق. وفق [قائمة Amazon](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) تشمل هذه الأجهزة Fire TV Stick 4K (2023) و4K Max (2023) و4K Plus (2025).
- **Fire OS 7 أو أقدم:** لن يتثبّت التطبيق، لأن تطبيقنا يحتاج إلى Android 10 و[Fire OS 7 مبني على Android 9](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html). ويشمل ذلك الجيل الثالث من Stick وStick Lite وأول إصدار من 4K Max.
- **Vega OS:** لا يتثبّت ملف Android الخاص بنا عليه. ومن هذه الأجهزة مثلًا 4K Select وإصدارات 2026، انظر [القائمة](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html).

إذا لم يناسبك، فاستخدم كابل HDMI من كمبيوتر أو [موجّهًا بخادمك الخاص](tv-console-router.ar.md#for-experienced-people-a-router).

## ثبّت تطبيق Android الخاص بنا

1. افتح Settings ← My Fire TV ← About، واختر اسم الجهاز، واضغط الزر الأوسط 7 مرات. ستظهر Developer Options.
2. من Amazon Appstore ثبّت تطبيقًا ينزّل الملفات عبر العنوان، مثل Downloader.
3. في Developer Options [اسمح بالتطبيقات من مصادر غير معروفة](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (أو Install unknown apps) لذلك التطبيق.
4. داخله، افتح [صفحة التنزيل](https://proxyworkbench.com/download.ar.html) واختر الملف `android-armv7.apk` ([أي ملف تأخذ](../phone/personal-vpn-android.md#which-file-to-take)). وإذا رفضه Fire TV فاختر `android-arm64.apk`.
5. ثبّته، وافتح **Workbench VPN**، ثم أوقف الإذن من الخطوة 3 مجددًا.
6. اضغط **اتصال**، واختر **فهمت، اتصل** (مع خوادم الغرباء أيضًا) أو **من دون خوادم يديرها غرباء**، ووافق على طلب VPN.

لا تُدخل كلمات المرور ولا تفتح المواقع المصرفية عبر خوادم الغرباء.

## جهاز التحكم داخل تطبيق Android

- تحرّك الأسهم الإطار المضيء، والزر الأوسط يضغط، وBack يعيدك إلى الصفحة السابقة.
- اضغط للأسفل تحت آخر صف للوصول إلى **الرئيسية** و**البلدان** و**المزيد**.
- لا يحتوي التلفاز على كاميرا: لا يمكن مسح رمز QR الخاص بخادمك هناك.
- إذا قال التطبيق إن Android لم يعرض نافذة الإذن، فلا يمكن تشغيل VPN. أوقف أي VPN آخر مضبوط بوصفه دائمًا. وإذا لم ينجح ذلك، فاستخدم الكابل أو الموجّه.

## حذف التطبيق

اضغط **قطع الاتصال**، ثم افتح على Fire TV المسار Settings ← Applications ← Manage Installed Applications ← Workbench VPN ← [Uninstall](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48).

هل هناك شيء لا يعمل؟ اسأل مساعدًا بالذكاء الاصطناعي أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
