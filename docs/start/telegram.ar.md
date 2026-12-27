---
layout: guide
lang: ar
title: "استعادة Telegram"
description: "شغّل رسائل Telegram من دون خادم ومن دون حساب أثناء عمل التطبيق."
entrance: open
order: 7
---

# استعادة Telegram

[English](telegram.md)

على الكمبيوتر لا تحتاج إلى خادم. يشغّل التطبيق بروكسي ويب محليًا على `127.0.0.1` (MTProto/SOCKS5) وينقل Telegram داخل TLS WebSocket إلى بوابة الويب الرسمية (`web.telegram.org`، [وسائل نقل Telegram MTProto](https://core.telegram.org/mtproto/mtproto-transports))، من دون خوادم أشخاص آخرين. عند تفعيل التجاوز من دون خادم، يمرّر التطبيق بوابة الويب عبره، وإذا تعذّر الوصول إلى عناوين الويب أثناء اتصال VPN فإنه ينتقل تلقائيًا إلى VPN العامل. يستطيع مزوّد الخدمة رؤية ذلك العنوان. يشفّر Telegram رسائلك بنفسه كالمعتاد. هذه الطريقة مخصصة للرسائل. للمكالمات، [اتصل بزر واحد](connect.ar.md) وشغّل [**Entire computer** (الكمبيوتر بالكامل)](whole-computer.ar.md). هل تريد بروكسي SOCKS5 مفحوصًا بدلًا من ذلك؟ راجع [بروكسيات Telegram المجانية العاملة](free-telegram-proxy.ar.md).

**الزر الذي تحتاج إليه: Turn on for Telegram** (التشغيل لـ Telegram)

## على الكمبيوتر

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

1. افتح Proxy Workbench واختر **Internet** (الإنترنت) على اليسار. هل التطبيق غير مثبت بعد؟ [نزّله](https://proxyworkbench.com/download.ar.html) و[افتحه بأمان](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. اضغط **All ways and settings** (كل الطرق والإعدادات)، ثم **Free ways: without a server, Telegram** (طرق مجانية: دون خادم، Telegram)، ثم **Telegram**.
3. اضغط **Turn on for Telegram** (التشغيل لـ Telegram). عندما يتغير الزر إلى **Open in Telegram** (فتح في Telegram)، اضغطه مجددًا.
4. يعرض Telegram نافذة صغيرة حول خادم بروكسي بالعنوان `127.0.0.1`. هذا هو كمبيوترك نفسه. اضغط **Connect Proxy** (توصيل البروكسي).
5. خلال ثوانٍ قليلة تبدأ محادثاتك بالتحديث.

<img src="../assets/screenshots/open/telegram-on.webp" alt="تم تشغيل Telegram مع ظهور زر Open in Telegram" width="440">

**معلومة مهمة.** لا يطلب Proxy Workbench أبدًا رمز التحقق أو كلمة مرور حسابك في Telegram.

أبقِ التطبيق قيد التشغيل أثناء استخدامك لـ Telegram. يمكنك إغلاق صفحته في المتصفح: وسيظل يعمل حتى تغلق التطبيق (على Mac من القائمة بجانب الساعة، وعلى Windows عبر **Quit Proxy Workbench** في قائمة ابدأ). بعد كل تشغيل للتطبيق، فعّله هنا مرة أخرى. هذه الطريقة مخصصة لـ Telegram على هذا الكمبيوتر فقط.

## على هاتف Android

1. افتح [Workbench VPN](phone-android.ar.md) واضغط **اتصال**.
2. انتظر حتى يظهر **متصل** وانظر إلى السطر تحته. هل يذكر اسم بلد؟ إذًا يمر Telegram عبر خادم. افتحه.
3. هل يقول السطر **دون خادم**؟ قد تفتح مواقع أخرى، لكن قد يبقى Telegram مغلقًا. اضغط **البلدان**، واختر بلدًا، ثم اتصل مجددًا: الآن يستخدم التطبيق خوادم فقط.

على iPhone، استخدم إحدى [هذه الطرق الثلاث](phone-iphone.ar.md).

## عندما لا تعود بحاجة إليه

في Telegram، افتح **الإعدادات ← متقدم ← نوع الاتصال** واختر **تعطيل البروكسي** (Disable proxy). إذا حذفت Proxy Workbench ونسيت هذه الخطوة، فسيظل Telegram يبحث عنه ولن يتصل.

## إذا لم يعمل

- **يستمر Telegram في محاولة الاتصال.** في التطبيق، اضغط **Turn off** (إيقاف)، ثم **Turn on for Telegram** (التشغيل لـ Telegram) و**Open in Telegram** (فتح في Telegram) مجددًا.
- **توقف Telegram بعد إغلاق التطبيق أو إعادة تشغيل الكمبيوتر.** شغّل التطبيق، وافتح المكان نفسه، واضغط **Turn on for Telegram** (التشغيل لـ Telegram) مجددًا. سيعيد Telegram الاتصال تلقائيًا. أو أوقف البروكسي كما هو موضح أعلاه.
- **لم يساعد شيء.** قد تحجب شبكتك موقع Telegram أيضًا. عندها [اتصل بزر واحد](connect.ar.md).

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
