---
layout: guide
lang: ar
title: "خادم Minecraft يرفض VPN أو البروكسي"
description: "اجعل Minecraft يتصل مباشرةً بينما تبقى التطبيقات الأخرى على VPN، على الكمبيوتر أو Android."
entrance: open
order: 23
---

# خادم Minecraft يرفض VPN أو البروكسي

[English](minecraft.md)

يرفض خادم Minecraft متعدد اللاعبين اتصالك أثناء تشغيل VPN أو بروكسي.

تحظر كثير من خوادم اللعب الجماعي عناوين VPN والبروكسي المعروفة لإيقاف البوتات والتحايل على الحظر. وتوصي [مساعدة Minecraft](https://help.minecraft.net/hc/en-us) أيضًا بفحص VPN والبروكسي وجدران الحماية وNAT والمنافذ عند فشل اللعب الجماعي. لا تنشئ استثناءً إلا إذا كنت موافقًا على إظهار عنوان IP الخاص بك لخادم اللعبة. قد تمر برامج أخرى تستخدم ملف Java نفسه خارج VPN أيضًا.

## على الكمبيوتر

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

1. افتح Proxy Workbench واختر **Internet** (الإنترنت) على اليسار. هل التطبيق غير مثبت بعد؟ [نزّله](https://proxyworkbench.com/download.ar.html) و[افتحه بأمان](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. اضغط **All ways and settings** (كل الطرق والإعدادات)، ثم **Choose which sites go through the connection** (اختر المواقع التي تمر عبر الاتصال).
3. على Windows أو Linux، تحت **Programs without the VPN** (برامج بلا VPN)، اضغط **Choose a program** (اختر برنامجًا) وأضف كلًا من مشغّل Minecraft وملف اللعبة أو Java الذي يشغّله (راجع [برنامج واحد عبر VPN](one-program.ar.md)).
4. إذا لم يكن في جهاز Mac خيار لاختيار البرامج، فاختر **Everything except** (الكل باستثناء) وأدخل اسم نطاق الخادم. يشمل ذلك نطاقاته الفرعية أيضًا.
5. اضغط **Save** (حفظ)، وأعد تشغيل Minecraft، وانضم إلى الخادم مجددًا.

## على هاتف Android

1. افتح [Workbench VPN](phone-android.ar.md) واضغط **المزيد**، ثم **التطبيقات التي تستخدم VPN**.
2. أوقف Minecraft كي يتصل مباشرةً بينما تبقى التطبيقات الأخرى على VPN.
3. أغلق Minecraft وافتحه مجددًا.

على الكمبيوتر، تتوقف قائمة الاستثناءات مؤقتًا أثناء تشغيل **Always hide my address** (إخفاء عنواني دائمًا). التزم دائمًا بقواعد كل خادم بشأن VPN والبروكسي.

## إذا لم يعمل

- ما زال الخادم يرفضك. تحقّق من أنك أضفت ملف Java التنفيذي الذي يستخدمه المشغّل.
- لعبة Minecraft نفسها محجوبة على شبكتك. أبقِ VPN قيد التشغيل، وفعّل **Entire computer** (الكمبيوتر كله)، وجرّب **Another server** (خادم آخر) أو [بروكسي خاص بك](own-proxy.ar.md) بدلًا من استثناء اللعبة.
- أخطاء أخرى في اللعب الجماعي. تأكد من تطابق إصدار اللعبة مع الخادم وتحقق من نصائح الحساب أو جدار الحماية في [مساعدة Minecraft](https://help.minecraft.net/hc/en-us).

هل هناك شيء لا يعمل؟ اسأل مساعدًا بالذكاء الاصطناعي أو راسل المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
