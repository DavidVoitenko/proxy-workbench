---
layout: guide
lang: ar
title: "Discord: الصوت ومشاركة الشاشة"
description: "أصلح أخطاء الصوت في Discord عبر VPN يدعم UDP ومرّر Discord وحده عبر VPN."
entrance: open
order: 33
---

# Discord: الصوت ومشاركة الشاشة

[English](discord.md)

لا تفتح دردشة Discord، أو يتوقف الصوت عند RTC Connecting أو No Route، أو تفشل مشاركة الشاشة.

توضح صفحة [أخطاء اتصال الصوت في Discord](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) أن صوت Discord يحتاج إلى UDP ولا يعمل إلا مع خدمات VPN التي تدعم UDP. ولا ينقل بروكسي المتصفح وحده صوت Discord.

## Discord وحده عبر VPN (Windows وLinux)

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

1. افتح Proxy Workbench واختر **Internet** (الإنترنت). اضغط **All ways and settings** (كل الطرق والإعدادات)، ثم **Choose which sites go through the connection** (اختيار المواقع التي تمر عبر الاتصال).
2. أكمل فقط إذا كان لا بأس أن تستخدم البرامج الأخرى عنوانك الحقيقي. تحت **Programs** (البرامج)، اختر **Only these programs through the VPN** (هذه البرامج فقط عبر VPN)، واضغط **Choose a program** (اختر برنامجًا)، واختر Discord (وإذا وضعته التحديثات داخل مجلد إصدار، فاختر ملف Discord التنفيذي داخله).
3. شغّل **Whole computer, every program (VPN)** (الكمبيوتر كله، كل البرامج) حتى يستطيع التطبيق التوجيه حسب البرنامج ونقل UDP.
4. اضغط **Save** (حفظ)، ثم **Connect** (اتصال) ([اختر ما يمر عبر VPN](whole-computer.ar.md)).

إذا لم يكن لدى جهاز Mac الخاص بك محدد برامج، فشغّل **Entire computer** (الكمبيوتر كله) للمكالمات الصوتية، أو استخدم **Only sites from my list** (مواقع قائمتي فقط) للدردشة عبر المتصفح.

## على هاتف Android

1. افتح [Workbench VPN](phone-android.ar.md)، واضغط **لأي غرض: كل شيء**، واختر **مكالمات** (أو افتح **المزيد** ← **الألعاب والمكالمات**).
2. اضغط **اتصال**. وإذا وافقت على أن ترى التطبيقات الأخرى عنوانك، فأوقفها من **المزيد** ← **التطبيقات التي تستخدم VPN**.
3. ارجع واضغط **إعادة الاتصال الآن** إذا طُلب منك ذلك. إذا كان Android يحظر الاتصالات بدون VPN، فلن تتمكن التطبيقات الأخرى من الوصول إلى الإنترنت.

غالبًا ما تُسقط الخوادم المجانية UDP أو ينقطع اتصالها في منتصف المكالمة. وللمكالمات الطويلة ومشاركة الشاشة يكون [خادمك الخاص](own-server.ar.md) أكثر ثباتًا. لا تُدخل كلمة مرور Discord عبر الخوادم العامة المجانية ([هل هو آمن؟](is-it-safe.ar.md)).

## إذا لم يعمل

- يبقى الصوت عند RTC Connecting أو No Route. تأكد من تشغيل **Entire computer** (الكمبيوتر كله)، ثم اضغط **Another server** (خادم آخر) للعثور على خادم يمرّر UDP.
- توقف Discord عن العمل بعد تحديث. قد ينقل التحديث ملف البرنامج. احذف السطر القديم واختر ملف Discord الجديد مجددًا.
- يعمل الصوت في المتصفح فقط. راجع قواعد جدار الحماية أو مكافحة الفيروسات لبرنامج Discord كما توصي [صفحة دعم Discord](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors).

هل هناك شيء لا يعمل؟ اسأل مساعدًا بالذكاء الاصطناعي أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
