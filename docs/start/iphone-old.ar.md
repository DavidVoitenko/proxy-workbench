---
layout: guide
lang: ar
title: "iPhone قديم: أي تطبيق مجاني يتثبّت على إصدار iOS لديك"
description: "جدول بالتطبيقات المجانية من App Store حسب إصدار iOS وماذا تفعل على iPhone يعمل بنظام iOS 12 أو 13 أو 14."
entrance: open
order: 14.2
---

# iPhone قديم: أي تطبيق مجاني يتثبّت على إصدار iOS لديك

[English](iphone-old.md)

تحقّق من إصدار iOS من **الإعدادات ← عام ← حول** ([Apple](https://support.apple.com/109065)). على iOS 15 وأحدث، تتثبّت التطبيقات الخمسة المجانية الرئيسية من App Store مباشرةً. على iOS 12 إلى 14، استخدم [Fair VPN](https://apps.apple.com/app/id1533873488) أو [OneClick](https://apps.apple.com/app/id1545555197)، أو اتصل عبر كمبيوتر على شبكة Wi-Fi المنزلية من دون تطبيق على iPhone.

| إصدار iOS | التطبيق المجاني (المطور) | معلومة مهمة |
| --- | --- | --- |
| iOS 15.5 أو أحدث | [Hiddify Proxy & VPN](https://apps.apple.com/app/id6596777532) (Holistic Resilience) وجميع تطبيقات iOS 15.0 | تحتوي [صفحة الخوادم](https://proxyworkbench.com/servers.ar.html) على زر **Hiddify** بضغطة واحدة |
| iOS 15.0 أو أحدث | [Karing](https://apps.apple.com/app/id6472431552) (SUPERNOVA NEBULA LLC)، [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215) (Flyfrog LLC)، [Streisand](https://apps.apple.com/app/id6450534064) (ARCADIA ODYSSEY INC.)، [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) (techlaim) | الصق رابط الاشتراك من [صفحة الخوادم](https://proxyworkbench.com/servers.ar.html)؛ راجع [جدول التطبيقات الخمسة](iphone-apps.ar.md) |
| iOS 14.0–14.8 | [OneClick](https://apps.apple.com/app/id1545555197) (WE MUM PTY LTD)، [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | يدعم OneClick بروتوكولات Shadowsocks وTrojan وVMess؛ ويعمل [ملف DNS المشفّر](iphone-dns-proxy.ar.md) لدينا أيضًا ([Apple](https://support.apple.com/102400)) |
| iOS 13.0–13.7 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.)، [1.1.1.1](https://apps.apple.com/app/id1423538627) (Cloudflare Inc.) | يقدّم 1.1.1.1 نظام DNS مشفّرًا وWARP، لكن الشبكات الصارمة قد تحجبه |
| iOS 12.0–12.5 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | يدعم VLESS وVMess وTrojan وShadowsocks |

تم التحقق من أقل إصدارات iOS ومجانية التطبيقات عبر App Store (`itunes.apple.com/lookup`).

## ماذا تفعل على iOS 12 إلى 14

1. ثبّت [Fair VPN](https://apps.apple.com/app/id1533873488) (iOS 12+) أو [OneClick](https://apps.apple.com/app/id1545555197) (iOS 14+). يتوقف توفر التطبيق على بلد حساب Apple الخاص بك.
2. افتح [صفحة الخوادم](https://proxyworkbench.com/servers.ar.html) وانسخ الرابط لأي بلد باستثناء بلدك، أو الصق مفتاح خادمك الخاص. قد تتخطى التطبيقات الأقدم البروتوكولات الأحدث (مثل REALITY أو Hysteria2)، لذا فضّل خوادم VLESS أو VMess أو Trojan أو Shadowsocks العادية أو خادمك الخاص.
3. إذا لم يتثبّت أي تطبيق على iPhone، فاستخدم **Without apps, over this Wi-Fi** (من دون تطبيقات، عبر شبكة Wi-Fi هذه) من كمبيوتر ([الدليل](phone-iphone.ar.md#2-من-دون-تطبيقات-عبر-شبكة-wi-fi-هذه)) أو [بوابة منزلية](home-gateway.ar.md) على Linux. يعمل كلاهما على أي إصدار iOS مع Wi-Fi.

يصنع أشخاص آخرون هذه التطبيقات، ولا يتحكم هذا المشروع فيها. تحقّق من اسم المطور في App Store كيلا تثبّت تطبيقًا مقلّدًا مدفوعًا.

يدير غرباء الخوادم المجانية ويرون المواقع التي تفتحها. لا تكتب كلمات المرور ولا تفتح مصرفك عبرها.

هل هناك شيء لا يعمل؟ اسأل مساعدًا بالذكاء الاصطناعي أو راسل المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
