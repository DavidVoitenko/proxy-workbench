---
layout: guide
lang: ar
title: "VPN مجاني على iPhone عبر Telegram Mini App"
description: "كيف تعمل صفحتنا بنقرة واحدة لـ iPhone في Safari وداخل Telegram، ولماذا يفتح Safari قبل تطبيق VPN، وماذا تفعل إذا كان Telegram محجوبًا."
entrance: open
order: 14.8
---

# VPN مجاني على iPhone عبر Telegram Mini App

[English](iphone-telegram.md)

لا يستطيع Telegram تشغيل VPN على iPhone بمفرده: تسمح Apple بذلك للتطبيقات المثبتة فقط. كما لا يستطيع Telegram Mini App تشغيل تطبيق آخر مباشرةً، لأن Telegram يسمح له فقط بفتح روابط `http` و`https` العادية.

تعمل [صفحة VPN الخاصة بـ iPhone](https://proxyworkbench.com/iphone.ar.html) مباشرةً في Safari وكتطبيق مصغّر داخل Telegram من دون خادم أو واجهة خلفية للبوت.

## كيف تتصل

1. افتح [صفحة VPN الخاصة بـ iPhone](https://proxyworkbench.com/iphone.ar.html) (أو افتحها من بوت المشروع داخل Telegram بعد نشره).
2. اختر **Karing** أو **Hiddify** أو **Happ**، وثبّته من App Store إذا لم يكن لديك بعد.
3. اختر بلدًا (تجنّب بلدك) أو أبقِ **All countries** (جميع البلدان).
4. اضغط **Add to Karing** (إضافة إلى Karing) أو التطبيق الذي اخترته.
   - في **Safari**، يطلب المتصفح فتح التطبيق فورًا.
   - في **Telegram**، يفتح Safari أولًا مع زر واحد. اضغط **Open** (فتح) هناك، ثم أكّد في الرسالة المنبثقة.
5. أكّد إضافة الاشتراك داخل التطبيق واضغط اتصال. في المرة الأولى، يطلب iPhone السماح بتكوين VPN: اضغط **السماح** وأدخل رمز الدخول.

للاطلاع على لقطات الشاشة خطوة بخطوة وحلول المشكلات لكل تطبيق، راجع [VPN مجاني على iPhone من دون كمبيوتر](iphone-without-computer.ar.md)، و[جدول التطبيقات الخمسة المجانية](iphone-apps.ar.md)، و[اختيار الطريقة الأنسب لـ iPhone](iphone.ar.md).

## الأمان والخصوصية

- يدير غرباء الخوادم المجانية ويرون المواقع التي تفتحها. لا تُدخل كلمات المرور ولا تفتح تطبيق البنك عبرها.
- **أشخاص آخرون يصنعون هذه التطبيقات.** تحقق من اسم المطوّر في App Store (Supernova Nebula LLC لـ Karing، وHolistic Resilience لـ Hiddify، وFlyfrog LLC لـ Happ).
- **لا يُقرأ شيء من Telegram.** لا تحمّل صفحتنا أي نص برمجي خارجي من `telegram.org`. وعند فتحها داخل Telegram، تزيل فورًا بيانات تشغيل Telegram (الاسم ومعرّف الحساب واللغة) من عنوان الصفحة، ولا تقرأها أبدًا، ولا ترسل شيئًا إلى المشروع. يرى GitHub عنوان IP الخاص بك عند تحميل الصفحة وقائمة الخوادم، مثل أي موقع ويب.

## هل لا يفتح Telegram؟

لا يمكن تحميل Mini App عندما يكون Telegram نفسه محجوبًا. افتح [صفحة VPN الخاصة بـ iPhone](https://proxyworkbench.com/iphone.ar.html) مباشرةً في Safari، أو راجع [بروكسي مجاني عامل لـ Telegram](free-telegram-proxy.ar.md) للحصول على بروكسيات SOCKS5 مجانية والجسر المحلي على الكمبيوتر.

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
