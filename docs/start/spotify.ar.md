---
layout: guide
lang: ar
title: "Spotify عبر Proxy Workbench"
description: "أدخل عنوان البروكسي المحلي في Spotify على الكمبيوتر، أو وصّل Spotify على Android."
entrance: open
order: 25
---

# Spotify عبر Proxy Workbench

[English](spotify.md)

لا يفتح Spotify على شبكتك، أو تريد أن يستخدم تطبيق Spotify على الكمبيوتر فقط Proxy Workbench.

## على الكمبيوتر

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

1. افتح Proxy Workbench واختر **Internet** (الإنترنت) على اليسار. هل التطبيق غير مثبت بعد؟ [نزّله](https://proxyworkbench.com/download.ar.html) و[افتحه بأمان](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. اضغط **All ways and settings** (كل الطرق والإعدادات)، ثم **Choose which sites go through the connection** (اختر المواقع التي تمر عبر الاتصال).
3. اختر **Only programs that I set up myself** (البرامج التي أضبطها بنفسي فقط) واضغط **Save** (حفظ)، أو اترك وضع VPN العادي يعمل إذا كانت تطبيقات أخرى تحتاجه أيضًا؛ راجع [برنامج واحد عبر VPN](one-program.ar.md).
4. اختر **Country** (البلد) عند الحاجة. اضغط **Connect** (اتصال). تحتفظ التطبيقات الأخرى باتصالها المعتاد وقد تُظهر عنوانك.
5. افتح **Details** (التفاصيل) وانسخ **Local address** (العنوان المحلي) (`127.0.0.1` ورقم المنفذ).
6. في تطبيق Spotify على الكمبيوتر، افتح قائمة ملفك الشخصي ← الإعدادات، ومرّر إلى إعدادات البروكسي، واختر HTTP أو SOCKS5، وأدخل `127.0.0.1` وذلك المنفذ، ثم أعد تشغيل Spotify.

## على هاتف Android

لا يحتوي Spotify على Android على حقل بروكسي. افتح [Workbench VPN](phone-android.ar.md)، واختر بلدًا مدعومًا تحت **البلدان**، ثم اضغط **اتصال**.

## ماذا تقول قواعد Spotify

تشير صفحة [اكتشاف إساءة الاستخدام في Spotify](https://support.spotify.com/us/article/abuse-detection/) إلى أن شبكات VPN أو البروكسيات قد تسبب خطأ حماية وتطلب من المستخدمين تعطيلها. بلد حسابك مرتبط بالمكان الذي سجلت فيه وطريقة الدفع ([إعدادات البلد أو المنطقة في Spotify](https://support.spotify.com/us/article/country-region-settings/)). لا تدخل كلمة مرور Spotify أو بطاقة الدفع عبر خوادم عامة مجانية ([ما مدى أمانه؟](is-it-safe.ar.md)).

## إذا لم يعمل

- يقول Spotify إنه يتعذر معالجة الطلب. اضغط **Another server** (خادم آخر) أو جرّب [بروكسيك الخاص](own-proxy.ar.md) إذا كان العنوان المشترك مُعلَّمًا.
- لا يوجد قسم للبروكسي أو لا يعمل. أعد بروكسي Spotify إلى No Proxy أو Auto-detect، ثم أعد Proxy Workbench إلى **Everything** (كل شيء) وشغّل **Entire computer** (الكمبيوتر بالكامل) ([اختر ما يمر عبر VPN](whole-computer.ar.md)).
- يتوقف Spotify عن العمل بعد إغلاق Proxy Workbench. أعد إعدادات بروكسي Spotify إلى Auto-detect أو No Proxy عندما لا يكون التطبيق قيد التشغيل.

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
