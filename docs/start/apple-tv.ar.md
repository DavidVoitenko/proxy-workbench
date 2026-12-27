---
layout: guide
lang: ar
title: "Apple TV عبر VPN"
description: "اضبط VPN على Apple TV (tvOS 17 أو أحدث) باستخدام تطبيق مجاني من App Store لخادمك الخاص، أو استخدم البوابة المنزلية على Linux دون تثبيت تطبيقات."
entrance: open
order: 20.8
---

# Apple TV عبر VPN

[English](apple-tv.md)

لا يعمل تطبيقنا على Apple TV. أمامك خياران رئيسيان: تثبيت تطبيق VPN مجاني من جهة خارجية على Apple TV (tvOS 17 أو أحدث) تضيف فيه خادمك الخاص أو قائمتنا المفتوحة، أو تشغيل [البوابة المنزلية](home-gateway.ar.md) على كمبيوتر Linux موصول بكابل دون تثبيت أي شيء على Apple TV.

## 1. تطبيق مجاني من App Store على Apple TV (tvOS 17 أو أحدث)

منذ إصدار [tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes)، يدعم كل من Apple TV HD وApple TV 4K تطبيقات VPN أصلية. هذان التطبيقان مجانيان في App Store دون مشتريات داخل التطبيق (تم التحقق في المتجر الأمريكي؛ وهما مطوّران خارج هذا المشروع، ويعتمد توفرهما على بلد حساب Apple الخاص بك):

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552)، المطوّر Supernova Nebula LLC، يتطلب tvOS 17.0 أو أحدث).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274)، المطوّر Flyfrog LLC، يتطلب tvOS 17.6 أو أحدث).

الخطوات:

1. افتح App Store على Apple TV وثبّت **Karing** أو **Happ - Proxy Utility for TV**. تحقق من اسم المطوّر حتى لا تثبّت تطبيقًا مقلّدًا.
2. جهّز رابط [خادمك الخاص](i-have-a-key.ar.md)، أو انسخ رابط قائمة بلد من [صفحة الخوادم](https://proxyworkbench.com/servers.ar.html).
3. اتبع شاشة الاستيراد في التطبيق (من هاتف أو رابط ويب) لإضافة الرابط إلى Apple TV.
4. ابدأ الاتصال ووافق على طلب VPN في tvOS.

تعود الخوادم المجانية في القائمة المفتوحة لأشخاص غرباء يمكنهم رؤية المواقع التي تُفتح: لا تسجّل الدخول إلى حسابات حساسة أو مواقع مصرفية عبرها ([ما مدى أمانه؟](is-it-safe.ar.md)).

## 2. بوابة منزلية على Linux (دون تطبيق على Apple TV)

تعمل هذه الطريقة على أي طراز Apple TV، بما في ذلك الطرازات القديمة، دون تغيير إعدادات الموجّه. تحتاج إلى كمبيوتر Linux يعمل دائمًا وموصول بالموجّه بكابل Ethernet ويشغّل Docker. تحقق أولًا مما إذا [كانت تناسبك](home-gateway.ar.md#هل-تناسبني-هذه-الطريقة).

1. شغّل الحاوية ونفّذ الأمر `steps` من دليل [VPN للمنزل كله](home-gateway.ar.md#الإعداد).
2. على Apple TV افتح **الإعدادات ← الشبكة** واختر اتصال **Wi-Fi** أو **Ethernet**.
3. افتح **تكوين IP** واختر **يدوي**، ثم أدخل عنوان IP للجهاز وقناع الشبكة الفرعية والموجّه (عنوان الحاوية) كما يعرضها `steps`.
4. افتح **تكوين DNS** واختر **يدوي**، ثم أدخل عنوان الحاوية.
5. أوقف IPv6 في إعدادات الموجّه حتى لا تتجاوز حركة المرور البوابة التي تدعم IPv4 فقط ([التحقق من IPv6](home-gateway.ar.md#تحقق-من-ipv6)).

ولإعادة Apple TV إلى الإنترنت العادي، أعد **تكوين IP** و**تكوين DNS** إلى **تلقائي**.

## طرق أخرى

- **انعكاس الشاشة الكاملة عبر AirPlay:** شغّل VPN على Mac أو iPhone أو iPad واعكس الشاشة الكاملة إلى Apple TV ([Apple AirPlay](https://support.apple.com/en-us/102661)). أما زر AirPlay داخل مشغّل الفيديو فيتجاوز VPN لأن Apple TV يجلب الفيديو بنفسه.
- **كابل HDMI أو موجّه:** وصّل كمبيوتر بكابل HDMI، أو اضبط [موجّهًا مع خادمك الخاص](tv-console-router.ar.md#لذوي-الخبرة-موجّه).

لا تحتوي طرازات Apple TV المنزلية على قائمة بروكسي يدوي ضمن إعدادات Wi-Fi؛ إذ يتطلب البروكسي اليدوي على tvOS ملفات تعريف MDM.

هل هناك شيء لا يعمل؟ اسأل مساعدًا بالذكاء الاصطناعي أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
