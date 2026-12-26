---
layout: guide
lang: ar
title: "إيقاف VPN لتطبيق واحد على iPhone"
description: "لماذا لا يسمح iOS عادةً باستثناء تطبيق واحد من VPN، وما الحلول العملية المتاحة على iPhone."
entrance: open
order: 14.4
---

# إيقاف VPN لتطبيق واحد على iPhone

[English](iphone-exclude-app.md)

لا يسمح iOS عادةً لتطبيق VPN عادي باستثناء تطبيق آخر بالاسم. تقصر Apple قواعد VPN لكل تطبيق على الأجهزة التي تديرها مؤسسة عبر MDM ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)). ولهذا لا يحتوي [Hiddify](https://apps.apple.com/app/id6596777532) ولا [Karing](https://apps.apple.com/app/id6472431552) على قائمة استثناءات للتطبيقات كما في Android.

## ما يمكنك استخدامه بدلًا من ذلك

### 1. قاعدة حسب اسم الموقع (النطاق)

إذا رفضت خدمة واحدة الاتصال عبر VPN، فأضف نطاقها (مثل نطاق مصرفك) إلى قواعد التوجيه المباشر في [Karing](https://apps.apple.com/app/id6472431552) أو [Streisand](https://apps.apple.com/app/id6450534064). ستذهب طلبات هذا النطاق مباشرةً بينما يبقى باقي الاتصال داخل VPN.

### 2. إيقاف VPN أثناء فتح ذلك التطبيق

باستخدام تطبيق **الاختصارات** (Shortcuts) من Apple ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) وتطبيق **Karing**، أنشئ عمليتي تحكم تلقائي:

1. **التحكم التلقائي ← + ← تطبيق**: اختر التطبيق، وحدد **مفتوح** (Is Opened)، واختر **التشغيل فورًا** (Run Immediately)، وأضف إجراء **Karing** لإيقاف VPN.
2. أنشئ تحكمًا تلقائيًا ثانيًا باختيار **مغلق** (Is Closed) يعيد تشغيل **Karing**.

راجع الخطوات الكاملة في [تشغيل VPN تلقائيًا على iPhone](iphone-auto-vpn.ar.md). انتبه إلى أنه طوال فترة فتح ذلك التطبيق يمر كل اتصال iPhone مباشرةً من دون VPN.

### 3. القواعد الإقليمية داخل التطبيق

اختر بلدك الحالي أثناء الإعداد: **المنطقة** (Region) في [Hiddify](https://apps.apple.com/app/id6596777532) أو **الدولة او المنطقة** (Country Or Region) في [Karing](https://apps.apple.com/app/id6472431552). يوجّه ذلك كثيرًا من المواقع المحلية مباشرةً تلقائيًا من دون بناء قائمتك الخاصة.

### 4. عبر كمبيوتر في المنزل

عندما يتصل iPhone عبر Proxy Workbench بطريقة **Without apps, over this Wi-Fi** (من دون تطبيقات، عبر شبكة Wi-Fi هذه) ([الدليل](phone-iphone.ar.md#2-من-دون-تطبيقات-عبر-شبكة-wi-fi-هذه))، افتح على الكمبيوتر **All ways and settings** (كل الطرق والإعدادات) ← **Choose which sites go through the connection** (اختر المواقع التي تمر عبر الاتصال) ← **All except** (الكل باستثناء)، وأضف النطاقات ثم اضغط **Save** (حفظ).

على Android وأجهزة الكمبيوتر، يعمل استثناء تطبيق واحد بالاسم مباشرةً ([برنامج واحد عبر VPN](one-program.ar.md)).

## تذكّر

أي موقع أو تطبيق يتصل مباشرةً يرى عنوان IP الحقيقي الخاص بك، ويرى مزود الإنترنت أنك تفتحه. للمصارف وكلمات المرور والمدفوعات، يكون الاتصال المباشر أكثر أمانًا عادةً من الخوادم المجانية التي يديرها غرباء.

هل هناك شيء لا يعمل؟ اسأل مساعدًا بالذكاء الاصطناعي أو راسل المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
