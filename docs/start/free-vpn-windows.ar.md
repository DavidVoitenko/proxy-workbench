---
layout: guide
lang: ar
title: "VPN مجاني لويندوز بدون تسجيل"
description: "ثبّت Proxy Workbench على Windows 10 أو 11 من دون حساب أو إعلانات، وتحقّق من الملف، واتصل بزر واحد."
entrance: open
order: 61
---

# VPN مجاني لويندوز بدون تسجيل

[English](free-vpn-windows.md)

Proxy Workbench تطبيق VPN مجاني ومفتوح المصدر لنظام Windows 10 و11 (64 بت) من دون حساب أو إعلانات أو وثائق. اضغط **Connect** (اتصال)، وسيبحث التطبيق عن خادم أو بروكسي يعمل مع إبقاء إعدادات المتصفح سهلة الاستعادة.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ar.html">تنزيل Proxy Workbench</a></p>

## كيف تتصل على Windows

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

1. نزّل مثبّت Windows (أو الأرشيف المحمول) من [صفحة التنزيل](https://proxyworkbench.com/download.ar.html) وقارن بصمة SHA-256 قبل فتحه. يمكنك أيضًا استخدام PowerShell: `irm https://proxyworkbench.com/install.ps1 | iex` ([تفاصيل الأمر الواحد](connect.ar.md#one-command)).
2. شغّل الملف. إذا عرض Windows رسالة «حماية Windows للكمبيوتر الشخصي»، اضغط **مزيد من المعلومات** (More info) ثم **التشغيل على أي حال** (Run anyway) ([لماذا يحذّر](../program/download-warnings.md#if-your-system-warns-about-a-download)).
3. افتح Proxy Workbench، واختر **Internet** (الإنترنت) على اليسار، واضغط **Connect** (اتصال).
4. اقرأ الملاحظة الأولى حول الخوادم المجانية: يديرها غرباء ويرون المواقع التي تفتحها. اضغط **Got it, connect** (فهمت، اتصل)، أو **Only without other people’s servers** (من دون خوادم أشخاص آخرين فقط) لتجاوزها.
5. انتظر حتى يظهر **You are connected** (أنت متصل) أو **On, without a server** (مفعّل، من دون خادم). للتطبيقات خارج المتصفح، شغّل [**Entire computer** (الكمبيوتر كله)](whole-computer.ar.md). اضغط **Disconnect** (قطع الاتصال) عند الانتهاء.

الخوادم المجانية يديرها غرباء: مناسبة للصفحات العامة والفيديو، لا لكلمات المرور أو البنك أو مستندات العمل ([هل هو آمن؟](is-it-safe.ar.md)). الشيفرة المصدرية مفتوحة بموجب AGPL-3.0-only.

## لماذا يحذّر Windows SmartScreen من المثبّت؟

لا يحمل إصدار Windows توقيع ناشر مدفوعًا بعد، لذا يعرض SmartScreen «ناشر غير معروف» حتى للملف الأصلي. تحقّق من بصمة SHA-256 على صفحة التنزيل أولًا، ولا تعطّل Smart App Control أو تحذيرات مكافح الفيروسات أبدًا.

## هل يعمل على Windows 7 أو مع Smart App Control؟

لا يعمل Proxy Workbench على Windows 7؛ يمكن لجهاز كمبيوتر أقدم استعارة الاتصال من جهاز أحدث على الشبكة المنزلية نفسها ([دليل Windows 7](windows-7.ar.md)). يحظر Smart App Control التطبيقات غير الموقعة، لذا أبقه مفعّلًا واستخدم كمبيوترًا آخر أو [هاتف Android](phone-android.ar.md).

## هل يمكنني تمرير برنامج Windows واحد فقط عبر VPN؟

نعم. تحت **All ways and settings → Choose which sites go through the connection → Programs** (كل الطرق والإعدادات ← اختيار المواقع التي تمر عبر الاتصال ← البرامج)، اختر **Only these programs through the VPN** (هذه البرامج فقط عبر VPN)، وأضف البرنامج، وشغّل **Whole computer, every program (VPN)** (الكمبيوتر كله، كل برنامج (VPN)) ([التفاصيل](one-program.ar.md)).

## إذا لم يعمل

- **يحذف مكافح الفيروسات ملف `mihomo-`.** هذا هو مساعد الشبكة مفتوح المصدر المرفق بالتطبيق. اتبع [الخطوات الدقيقة](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) بدلًا من إيقاف مكافح الفيروسات.
- **المتصفح فقط يستخدم VPN.** شغّل [**Entire computer** (الكمبيوتر كله)](whole-computer.ar.md) ووافق على نافذة إذن Windows.
- **لا يوجد إنترنت بعد تعطل.** أعد فتح Proxy Workbench لاستعادة إعدادات البروكسي، أو اقرأ [إصلاح الإنترنت بعد VPN](fix-internet.ar.md).

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
