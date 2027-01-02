---
layout: guide
lang: ar
title: "WireGuard على Linux مع واجهة نوافذ"
description: "وصّل ملف WireGuard أو AmneziaWG بصيغة .conf داخل نافذة Proxy Workbench على Linux."
entrance: expert
order: 37
---

# WireGuard على Linux مع واجهة نوافذ

[English](wireguard-linux-window.md)

لديك ملف WireGuard بصيغة `.conf` على Linux وتريد الاتصال من نافذة Proxy Workbench بدلًا من تشغيل `wg-quick` يدويًا.

يدعم Proxy Workbench بالفعل طريقتين لاستخدام ملف `.conf` على Linux: لصقه في نافذة **الإنترنت** (يدعم كلًا من WireGuard وAmneziaWG)، أو تسجيل ملف تعريفي مؤقت في NetworkManager.

1. افتح Proxy Workbench على Linux واختر **الإنترنت** على اليسار. هل التطبيق غير مثبت بعد؟ [نزّله](https://proxyworkbench.com/download.ar.html) و[افتحه بأمان](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. افتح ملف `.conf` في محرر نصوص وانسخه بالكامل (قسمَي `[Interface]` و`[Peer]`). إذا كنت تفضّل قراءة الملف مرة واحدة من الطرفية، فشغّل `proxy-workbench unblock add --file tunnel.conf` وتخطَّ الخطوة 3.
3. اضغط **لدي بروكسي خاص بي**، والصق المحتويات في الحقل، واضغط **فحص واتصال**.
4. انتظر ظهور **أنت متصل**. لتمرير التطبيقات خارج المتصفح عبر WireGuard أيضًا، افتح **كل الطرق والإعدادات** وشغّل **الكمبيوتر كله** (راجع [اختر ما يمر عبر VPN](whole-computer.ar.md)).
5. اضغط **قطع الاتصال** عندما تريد عودة الإنترنت العادي.

## وضع NetworkManager الأصلي (من دون لصق المفاتيح)

إذا أردت أن يدير NetworkManager في Linux النفق من دون لصق المفاتيح في مربع نص، فشغّل تطبيق سطح المكتب باستخدام `PROXY_WORKBENCH_HOST_VPN=1` (يتطلب NetworkManager و`nmcli` و`busctl` مع JSON وPyGObject). أوقف وصول الشبكة المحلية (LAN) إلى البوابة، وافتح **البوابة ← WireGuard مؤقت**، وأدخل المسار الكامل لملف `.conf` (بصلاحيات `0400` أو `0600`)، ثم اضغط **مراجعة التسجيل ← تسجيل ملف التعريف** و**مراجعة الاتصال ← توصيل VPN**. المتطلبات الكاملة: [دليل ملف WireGuard التعريفي](../vpn/wireguard-profile.md) (بالروسية).

## إذا لم يعمل

- **لا يتعرّف البرنامج على النص.** تأكد من نسخ قسمَي `[Interface]` (`PrivateKey` و`Address`) و`[Peer]` (`PublicKey` و`Endpoint`) بالكامل.
- **خيار «الكمبيوتر كله» مخفي على Linux.** ثبّت `polkit` (`pkexec`) وأعد تشغيل Proxy Workbench.
- **يرفض «WireGuard مؤقت» الملف.** شغّل `chmod 600 file.conf`، وعطّل وصول الشبكة المحلية (LAN) إلى البوابة، وأزل أوامر `PreUp`/`PostUp` أو حقول AmneziaWG. بالنسبة إلى AmneziaWG، استخدم خطوات تبويب **الإنترنت** أعلاه.
- **تحتاج إلى إبقاء المفاتيح خاصة.** لا ترسل ملف `.conf` أو مفاتيحه في الدردشات أو التقارير العامة أبدًا.

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
