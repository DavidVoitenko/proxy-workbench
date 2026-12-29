---
layout: guide
lang: ar
title: "VPN مجاني لماك بدون تسجيل"
description: "استخدم Proxy Workbench على macOS (Apple Silicon وIntel) من دون حساب أو إعلانات، مع دعم Safari ووضع Mac بالكامل."
entrance: open
order: 62
---

# VPN مجاني لماك بدون تسجيل

[English](free-vpn-mac.md)

Proxy Workbench تطبيق VPN مجاني ومفتوح المصدر لنظام macOS (Apple Silicon وIntel) من دون حساب أو إعلانات أو تسجيل. يضبط افتراضيًا بروكسي نظام macOS ليعمل Safari والمتصفحات الأخرى فورًا، ويعيد إعداداتك عند قطع الاتصال.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ar.html">تنزيل Proxy Workbench</a></p>

## كيف تتصل على Mac

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

1. نزّل ملف `.dmg` المناسب لجهاز Mac من [صفحة التنزيل](https://proxyworkbench.com/download.ar.html) (أو ثبّته عبر الطرفية: `curl -fsSL https://proxyworkbench.com/install.sh | sh`) وتحقّق من بصمة SHA-256 أولًا.
2. افتح صورة القرص واسحب Proxy Workbench إلى مجلد **التطبيقات** (Applications).
3. شغّل التطبيق. إذا قال macOS إنه لم يتمكن من التحقق من التطبيق، اضغط **تم** (Done)، ثم افتح **إعدادات النظام ← الخصوصية والأمان ← الأمان** واضغط **الفتح على أي حال** (Open Anyway) ([التفاصيل](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. اختر **Internet** (الإنترنت) على اليسار واضغط **Connect** (اتصال). أدخل كلمة مرور مسؤول macOS إذا طلب النظام تغيير إعدادات البروكسي.
5. انتظر حتى يظهر **You are connected** (أنت متصل) أو **On, without a server** (مفعّل، من دون خادم). اقطع الاتصال من التطبيق أو من أيقونة شريط القوائم بجانب الساعة.

الخوادم المجانية يديرها غرباء: لا تفتح البنك أو كلمات المرور أو مستندات العمل عبرها ([هل هو آمن؟](is-it-safe.ar.md)). للبرامج التي تتجاهل بروكسي النظام، شغّل [**Entire computer** (الكمبيوتر كله)](whole-computer.ar.md).

## لماذا يقول macOS إنه لم يتمكن من التحقق من التطبيق؟

لا يحمل إصدار Mac توقيع Apple Developer المدفوع بعد، لذا يحذّر Gatekeeper حتى للملفات الأصلية. لا تعني هذه الرسالة وجود برنامج ضار. تحقّق من بصمة SHA-256 في صفحة التنزيل قبل استخدام **الفتح على أي حال** (Open Anyway).

## هل يعمل مع Safari؟

نعم. في الوضع الافتراضي **Browser and most programs** (المتصفح ومعظم البرامج)، يحدّث Proxy Workbench إعدادات بروكسي HTTP وHTTPS في macOS، فيستخدم Safari الاتصال من دون أي إضافة متصفح ([دليل Safari على Mac](safari-mac.ar.md)).

## هل يمكنني اختيار تطبيقات فردية لتمر عبر VPN على Mac؟

لا. لا يخبر macOS التطبيق بدقة أي برنامج فتح الاتصال، لذا تُخفى قائمة البرامج الفردية على Mac. استخدم **Everything except** (كل شيء باستثناء) أو **Only sites from my list** (المواقع من قائمتي فقط) تحت **Choose which sites go through the connection** (اختيار المواقع التي تمر عبر الاتصال) بدلًا من ذلك ([التفاصيل](whole-computer.ar.md#بعض-المواقع-فقط)).

## إذا لم يعمل

- **لا يزال Safari يعرض بلدك القديم.** أوقف iCloud Private Relay مؤقتًا في إعدادات macOS أو شغّل [**Entire computer** (الكمبيوتر كله)](whole-computer.ar.md) ([دليل Safari](safari-mac.ar.md)).
- **زر الفتح على أي حال غير ظاهر.** شغّل التطبيق مرة واحدة أولًا ليسجّل macOS المحاولة؛ يظهر الزر لمدة ساعة تقريبًا.
- **لا يوجد زر تم (Done).** لديك macOS 14 أو إصدار أقدم. اضغط **إلغاء** (Cancel)، ثم انقر التطبيق في مجلد **Applications** مع الاستمرار في الضغط على Control، واختر **فتح** (Open) ثم **فتح** مرة أخرى.
- **يعمل VPN آخر.** افصل VPN الآخر أولًا، أو راجع [متصل، لكن لا يفتح شيء](connected-but-nothing-opens.ar.md).
- **لا يوجد إنترنت بعد تعطل.** أعد فتح Proxy Workbench لاستعادة إعدادات البروكسي، أو اتبع [إصلاح الإنترنت بعد VPN](fix-internet.ar.md).

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
