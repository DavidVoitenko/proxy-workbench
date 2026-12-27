---
layout: guide
lang: ar
title: "VPN Gate والخوادم العامة المجانية"
description: "لا يتضمّن Proxy Workbench خوادم ترحيل VPN Gate، وإليك كيفية الاتصال بقائمتنا الخاصة من الخوادم المجانية بدلًا منها."
entrance: open
order: 42
---

# VPN Gate والخوادم العامة المجانية

[English](vpn-gate.md)

أنت تبحث عن خوادم تطوعية مجانية مثل [VPN Gate](https://www.vpngate.net/) (مشروع جامعة تسوكوبا) أو تحاول فتح ملف `.ovpn` من VPN Gate في Proxy Workbench.

لا يتضمّن Proxy Workbench خوادم VPN Gate، ولا يمكنه فتح ملفات `.ovpn` أو SoftEther أو L2TP/IPsec أو MS-SSTP. بدلًا من ذلك، يستخدم دليله الخاص من الخوادم العامة المجانية (VLESS وVMess وShadowsocks وTrojan وHysteria2 وغيرها)، ويتم تحديثه كل 3 ساعات على [صفحة الخوادم المباشرة](https://proxyworkbench.com/servers.ar.html).

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

1. افتح Proxy Workbench، وانتقل إلى **Internet** (الإنترنت)، واضغط **Connect** (اتصال). اسمح بالخوادم المجانية مرة واحدة عبر **Got it, connect** (فهمت، اتصل).
2. تحتاج إلى اليابان أو بلد آخر؟ اضغط **Country** (البلد) (على Android: **البلدان**)، واكتب اسم البلد أو `JP`، واختره ([اختر بلدًا](choose-country.ar.md)).
3. لمعرفة البلدان التي تستجيب الآن، راجع [صفحة الخوادم](https://proxyworkbench.com/servers.ar.html).
4. إذا كنت تحتاج تحديدًا إلى خوادم ترحيل VPN Gate لبروتوكولات SoftEther أو OpenVPN أو L2TP/IPsec، فنزّلها مباشرة من [vpngate.net](https://www.vpngate.net/) واستخدم تطبيق عميل يدعم تلك البروتوكولات.

يُدار كل من خوادم الترحيل التطوعية في VPN Gate وخوادمنا العامة المجانية من قِبل غرباء يمكنهم رؤية المواقع التي تفتحها. لا تستخدمها أبدًا لكلمات المرور أو المعاملات المصرفية عبر الإنترنت ([ما مدى أمانه؟](is-it-safe.ar.md)).

## إذا لم يعمل

- **يُرفض ملف `.ovpn`.** لا يدعم Proxy Workbench بروتوكولَي OpenVPN وSoftEther. استخدم خوادمنا المجانية المدمجة، أو افتح ملفات إعداد VPN Gate في العميل الموصى به.
- **لا يوجد خادم يعمل في البلد الذي تريده.** اضغط **Search for more** (ابحث عن المزيد) (على Android: **تابع البحث**)، أو اختر بلدًا مجاورًا يستجيب الآن.
- **تحتاج إلى خادم مستقر كل يوم.** تظهر الخوادم العامة المجانية وتختفي؛ فكّر في [إعداد خادمك الخاص](own-server.ar.md).

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
