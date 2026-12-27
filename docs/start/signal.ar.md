---
layout: guide
lang: ar
title: "رسائل Signal ومكالماته وبروكسي TLS"
description: "وصّل رسائل Signal ومكالماته عبر VPN، أو أدخل رابط بروكسي TLS لتطبيق Signal."
entrance: open
order: 31
---

# رسائل Signal ومكالماته وبروكسي TLS

[English](signal.md)

لا يرسل Signal الرسائل أو يفشل في توصيل المكالمات الصوتية ومكالمات الفيديو على شبكتك.

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

## ما عليك فعله

1. جرّب أولًا ميزة تجاوز الرقابة المدمجة في Signal (إعدادات Signal ← الخصوصية ← متقدم ← تجاوز الرقابة) إذا كانت متاحة على جهازك.
2. على الكمبيوتر، افتح Proxy Workbench، واختر **Internet** (الإنترنت)، واضغط **Connect** (اتصال)، وشغّل **Entire computer** (الكمبيوتر بالكامل) ([اختر ما يمر عبر VPN](whole-computer.ar.md)) كي يمر Signal Desktop وحركة مكالمات UDP عبر VPN.
3. على هاتفك، افتح رابط بروكسي Signal (`https://signal.tube/#...`) من شخص تثق به ووافق داخل Signal ([دعم بروكسي Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).
4. لتشغيل بروكسي TLS خاص بك على خادم، اتبع دليل [Signal-TLS-Proxy](https://github.com/signalapp/Signal-TLS-Proxy) الرسمي. لا يقوم Proxy Workbench بإعداد بروكسي Signal TLS تلقائيًا.

## على هاتف Android

1. افتح [Workbench VPN](phone-android.ar.md)، واضغط **لأي غرض: كل شيء**، ثم اختر **مكالمات**.
2. اضغط **اتصال** وتحقق من **المزيد** ← **الألعاب والمكالمات** إذا لم تكن جودة الصوت مستقرة.

يشفّر Signal الرسائل والمكالمات من طرف إلى طرف، لذلك لا يستطيع خادم البروكسي أو VPN قراءة محتوى الرسائل، لكن البروكسي يرى عنوان IP الخاص بك. تحتاج مكالمات Signal إلى TCP 443 وتعمل بأفضل شكل عند السماح بـ UDP (بما في ذلك المنفذين 3478 و10000 للمكالمات الجماعية) ([دعم Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## إذا لم يعمل

- الرسائل تعمل، لكن المكالمات تفشل. ربما يحجب الخادم UDP. اضغط **Another server** (خادم آخر) على الكمبيوتر، أو استخدم **الألعاب والمكالمات** على Android.
- يبقى Signal Desktop غير متصل. تأكد من تشغيل **Entire computer** (الكمبيوتر بالكامل).
- رابط بروكسي TLS لا يتصل. راجع الشخص الذي يديره، أو انتقل إلى VPN بدلًا منه.

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
