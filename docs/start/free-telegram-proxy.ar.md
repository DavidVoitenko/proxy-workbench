---
layout: guide
lang: ar
title: "بروكسي مجاني يعمل لـ Telegram"
description: "شغّل Telegram عبر جسر محلي بلا خوادم غرباء، أو بروكسيات SOCKS5 مجانية وحديثة تُفحص كل 3 ساعات، أو VPN بزر واحد."
entrance: open
order: 7.5
---

# بروكسي مجاني يعمل لـ Telegram

[English](free-telegram-proxy.md)

لديك ثلاث طرق في Proxy Workbench: جسر محلي على كمبيوتر بلا خادم طرف ثالث، أو بروكسيات SOCKS5 مجانية ومفحوصة من [صفحة الخوادم](https://proxyworkbench.com/servers.ar.html#links-proxies) أو التطبيق، أو VPN كامل بزر واحد.

**الزر الذي تحتاج إليه: Turn on for Telegram**

## 1. جسر محلي على كمبيوتر (بلا خادم طرف ثالث)

الأفضل للرسائل على كمبيوتر من دون تمرير بياناتك عبر غرباء:

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

1. افتح Proxy Workbench واختر **Internet** (الإنترنت).
2. افتح **All ways and settings → Free ways: without a server, Telegram → Telegram** (كل الطرق والإعدادات ← طرق مجانية: بلا خادم، وTelegram ← Telegram).
3. اضغط **Turn on for Telegram** (تشغيل لـ Telegram)، ثم **Open in Telegram** (فتح في Telegram).
4. في Telegram، اضغط **Connect Proxy** (`127.0.0.1`). اترك Proxy Workbench قيد التشغيل أثناء الدردشة.

الخطوات الكاملة وطريقة الإيقاف لاحقًا: [إعادة تشغيل Telegram](telegram.ar.md).

## 2. بروكسيات SOCKS5 مجانية ومفحوصة

- **من الصفحة المباشرة:** افتح [servers.ar.html](https://proxyworkbench.com/servers.ar.html#links-proxies) وانسخ `proxies/socks5.txt` (تُحدّث كل 3 ساعات بفحوصات GitHub، واستخدم رابط **مرآة** إذا لم يفتح GitHub). الصق عنوانًا في إعدادات البروكسي في Telegram.
- **في تطبيق الكمبيوتر:** اختر **Check → More settings** (فحص ← مزيد من الإعدادات)، وحدّد **Telegram web page** (صفحة ويب Telegram) ضمن **What do you need?** (ماذا تحتاج؟)، واضغط **Find** (بحث). اضغط **Copy** (نسخ) لقائمة العناوين التي تعمل، أو شغّل **Gateway** (`127.0.0.1:8899`) واضغط **Open in Telegram Desktop** (فتح في Telegram Desktop). انظر [العثور على بروكسيات مجانية](find-free-proxies.ar.md) و[عنوان واحد لبرنامجي](one-address.ar.md).
- **على هاتف Android:** في **Workbench VPN**، افتح **المزيد ← بروكسيات مجانية ← ابحث عن بروكسيات**، وصفِّ النتائج حسب **SOCKS5**، وانسخ عنوانًا والصقه في إعدادات البروكسي في Telegram.

## بصدق عن البروكسيات المجانية لـ Telegram

- **المكالمات الصوتية والمرئية:** فحص **Telegram web page** يختبر صفحة الويب العامة فقط، لا المكالمات. معظم بروكسيات SOCKS5 المجانية والبوابة المحلية لا تنقل UDP. للمكالمات، اتصل بزر واحد وشغّل [**Entire computer**](whole-computer.ar.md) (الكمبيوتر كله)، أو استخدم **Workbench VPN** على Android مع خادم يمرّر UDP.
- **عمر قصير:** تتوقف البروكسيات المجانية بسرعة. أعد فحصها قبل الاستخدام مباشرة.
- **الأمان:** يدير غرباء البروكسيات المجانية. لا يطلب Proxy Workbench أبدًا رمز دخول Telegram أو كلمة مرورك ([الأسئلة الشائعة في Telegram](https://telegram.org/faq)). يشفر Telegram رسائلك بنفسه كالمعتاد.
- **البروكسيات الخاصة بك:** إذا كانت لديك قائمة SOCKS5 أو MTProto خاصة بك، فانظر [نقل إعدادات SOCKS5 وMTProto الشخصية](../gateway/telegram-profile.md).

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
