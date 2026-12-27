---
layout: guide
lang: ar
title: "استخدام Safari على Mac عبر Proxy Workbench"
description: "مرّر Safari عبر Proxy Workbench باستخدام إعدادات بروكسي النظام في macOS، من دون إضافة متصفح."
entrance: open
order: 41
---

# استخدام Safari على Mac عبر Proxy Workbench

[English](safari-mac.md)

أنت تتصفح عبر Safari على Mac وتريد تمريره عبر Proxy Workbench، لأن إضافة المتصفح لدينا تعمل في Chrome وFirefox وليس في Safari.

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

1. افتح Proxy Workbench على جهاز Mac، واختر **Internet** (الإنترنت) على اليسار، واضغط **Connect** (اتصال).
2. انتظر ظهور **You are connected** (أنت متصل) أو **On, without a server** (يعمل، بلا خادم). في الوضع الافتراضي **Browser and most programs** (المتصفح ومعظم البرامج)، يضبط Proxy Workbench بروكسي HTTP وHTTPS على خدمة الشبكة النشطة في macOS، ويستخدمه Safari تلقائيًا ([إعدادات البروكسي في Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
3. إذا طلب macOS كلمة مرور المسؤول لتغيير إعدادات بروكسي الشبكة، فأكّدها في نافذة النظام.
4. افتح Safari وتحقق من العنوان الذي تراه المواقع ([تحقّق من السرعة والعنوان](check-connection.ar.md)). عندما يعرض التطبيق **On, without a server** (يعمل، بلا خادم)، تظل المواقع ترى عنوانك الحقيقي.
5. عند الانتهاء، اضغط **Disconnect** (قطع الاتصال) في التطبيق أو من شريط قائمة Mac بجانب الساعة. يعيد Proxy Workbench إعدادات البروكسي السابقة في macOS.

لا تُدخل كلمات المرور ولا تفتح المواقع المصرفية عبر خوادم الغرباء المجانية ([ما مدى أمانه؟](is-it-safe.ar.md)).

## إذا لم يعمل

- **يتجاهل Safari البروكسي أو يعرض بلدك القديم.** تحقّق من [iCloud Private Relay](https://support.apple.com/en-us/102602) في **إعدادات النظام ← حساب Apple ← iCloud ← الإخفاء الخاص** وأوقفه مؤقتًا أثناء استخدام Proxy Workbench، أو شغّل [**Entire computer** (الكمبيوتر بالكامل)](whole-computer.ar.md).
- **تريد التحقق مما طبّقه macOS.** في Safari افتح **Safari ← الإعدادات ← متقدم ← الوكلاء ← تغيير الإعدادات** ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
- **هناك VPN آخر قيد التشغيل بالفعل.** اقطع اتصاله أو اتبع [Keep another VPN on while browsing](../vpn/connection-control.md#keep-another-vpn-on-while-browsing).
- **لا يوجد إنترنت بعد تعطّل التطبيق.** أعد فتح Proxy Workbench ليعيد الإعدادات، أو راجع [إصلاح الإنترنت بعد VPN](fix-internet.ar.md).

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
