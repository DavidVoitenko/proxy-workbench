---
layout: guide
lang: ar
title: "VPN مجاني لنظام Linux بدون تسجيل"
description: "شغّل Proxy Workbench على Linux عبر AppImage أو التثبيت بأمر واحد أو سطر الأوامر، مع قواعد لكل تطبيق ودعم الخوادم بلا شاشة."
entrance: open
order: 64
---

# VPN مجاني لنظام Linux بدون تسجيل

[English](free-vpn-linux.md)

Proxy Workbench تطبيق VPN مجاني ومفتوح المصدر (AGPL-3.0-only) لأجهزة وخوادم Linux من دون حساب ومن دون إعلانات. استخدم AppImage أو المثبّت بأمر واحد أو أداة سطر الأوامر لتمرير المتصفح أو برنامج واحد أو الجهاز كله.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.ar.html">تنزيل Proxy Workbench</a></p>

## كيف تثبّت التطبيق وتتصل على Linux

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

1. نزّل ملف AppImage لنظام Linux من [صفحة التنزيل](https://proxyworkbench.com/download.ar.html) وتحقّق منه عبر `sha256sum 'FILE'`. أو ثبّته بأمر واحد: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([التفاصيل](connect.ar.md#one-command)).
2. إذا كنت تستخدم AppImage مباشرة، نفّذ `chmod u+x 'FILE'` وشغّله. يُفتح التطبيق في متصفحك.
3. اختر **Internet** (الإنترنت) على اليسار واضغط **Connect** (اتصال).
4. اقرأ الملاحظة الأولى حول الخوادم المجانية واختر **Got it, connect** (فهمت، اتصل)، أو **Only without other people’s servers** (من دون خوادم أشخاص آخرين فقط) لتجاوزها.
5. لأدوات الطرفية والتطبيقات التي تتجاهل بروكسي النظام، شغّل [**Entire computer** (الكمبيوتر كله)](whole-computer.ar.md) وأكّد نافذة `polkit`/`pkexec`.

الخوادم المجانية يديرها غرباء: تجنّب كلمات المرور والبنك ومفاتيح العمل عليها ([هل هو آمن؟](is-it-safe.ar.md)). إذا كنت تفضّل نافذة سطح مكتب لـ WireGuard، راجع [WireGuard على Linux مع نافذة](wireguard-linux-window.ar.md).

## هل يعمل على خادم Linux من دون شاشة؟

نعم. مع نواة 5.12 أو أحدث، يوجّه الأمر `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` الخادم كله عبر عنوانك ويبقي منفذ SSH قابلًا للوصول. الخطوات الكاملة وإعداد `systemd`: [إرسال كل نظام Linux عبر عنوان واحد](linux-whole-system.ar.md).

## هل يمكنني تمرير برنامج Linux واحد فقط عبر VPN؟

نعم. في تطبيق سطح المكتب اختر **Only these programs through the VPN** (هذه البرامج فقط عبر VPN) تحت **Choose which sites go through the connection → Programs** (اختيار المواقع التي تمر عبر الاتصال ← البرامج) وشغّل **Entire computer** (الكمبيوتر كله). وفي الطرفية، مرّر `--device --only-app /path/to/program` ([التفاصيل](whole-computer.ar.md#بعض-البرامج-فقط)).

## كيف أُزيل Proxy Workbench بشكل نظيف؟

نفّذ `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` لإزالة التطبيق مع الاحتفاظ ببياناتك بعد استعادة إعدادات بروكسي النظام. راجع [إزالة التطبيق](remove-the-app.ar.md) إذا لزم تنظيف يدوي.

## إذا لم يعمل

- **مفتاح Entire computer (الكمبيوتر كله) مخفي.** ثبّت `polkit` (`pkexec` في بعض التوزيعات) وأعد تشغيل التطبيق.
- **يعمل VPN آخر (WireGuard أو Tailscale).** يرفض `--device` استبداله؛ افصله أولًا أو استخدم وضع المتصفح فقط.
- **لا يعمل ملف AppImage.** تحقّق من `chmod u+x 'FILE'` وما إذا كان نظامك يدعم FUSE، أو جرّب أداة سطر الأوامر.
- **تنقطع الخوادم المجانية كثيرًا.** للخوادم اليومية أو أجهزة العمل، [خادمك الخاص](own-server.ar.md) أكثر ثباتًا.

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
