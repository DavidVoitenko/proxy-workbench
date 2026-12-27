---
layout: guide
lang: ar
title: "كيفية إيقاف أو إزالة أي VPN"
description: "أوقف VPN أو احذفه على iPhone أو Android أو Windows أو Mac، واستعد الإنترنت إذا انقطع."
entrance: both
order: 6
---

# كيفية إيقاف أو إزالة أي VPN

[English](turn-off-vpn.md)

إيقاف VPN يبقيه على الجهاز، أما إزالته فتحذفه. وفي الحالتين تستمر الخطة المدفوعة: راجع [كيفية إلغائها](cancel-vpn-subscription.ar.md). هل الجهاز من العمل أو المدرسة؟ اسأل المسؤولين عنه أولًا.

## iPhone وiPad

1. افتح **الإعدادات ← عام ← VPN وإدارة الجهاز**.
2. لإيقاف VPN، اقطع الاتصال به من هناك.
3. لإزالته، اضغط «i» بجانبه، ثم **حذف VPN**، وأكّد ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)).
4. احذف تطبيق VPN أيضًا: اضغط مطولًا على أيقونته، واختر **إزالة التطبيق** ثم احذفه ([Apple](https://support.apple.com/en-us/101550)).

## يعمل VPN على iPhone من تلقاء نفسه

- **الاتصال عند الطلب.** اضغط «i» بجانب VPN. إذا رأيت **الاتصال عند الطلب** (Connect On Demand)، فأوقفه.
- **التطبيق.** قد يضيف تطبيق VPN الشبكة مجددًا. أوقف الاتصال التلقائي داخله، أو احذف التطبيق.
- **ملف التعريف.** في **الإعدادات ← عام ← VPN وإدارة الجهاز**، اضغط ملف التعريف الذي لا تريده، ثم **حذف ملف التعريف**، وأعد تشغيل iPhone. ستُحذف أيضًا الإعدادات والتطبيقات التي جاءت مع الملف ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).

## Android

1. افتح **الإعدادات ← الشبكة والإنترنت ← VPN**. تختلف الأسماء بين الهواتف: إذا لم تجده، فابحث في الإعدادات عن «VPN».
2. اضغط أيقونة الترس بجانب VPN وأوقفه. هل خيار **VPN قيد التشغيل دائمًا** مفعّل؟ أوقفه أيضًا.
3. لإزالته، اضغط **نسيان** أو **حذف** ([Google](https://support.google.com/android/answer/9089766)).
4. هل جاء مع تطبيق؟ في **Google Play**، اضغط صورة ملفك الشخصي، ثم **إدارة التطبيقات والأجهزة**، ثم **إدارة**، واختر التطبيق واضغط **إلغاء التثبيت** ([Google](https://support.google.com/googleplay/answer/13627402)).

## Windows

1. لإيقافه، اختر أيقونة الشبكة على شريط المهام وأوقف VPN. وتظهر الشبكات نفسها في **الإعدادات ← الشبكة والإنترنت ← VPN** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)).
2. إذا كان لـ VPN برنامجه الخاص: افتح **الإعدادات ← التطبيقات ← التطبيقات المثبتة**، واعثر عليه، واضغط النقاط الثلاث ثم **إلغاء التثبيت** ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)).
3. يمكن إزالة الاتصال الذي أُضيف إلى Windows يدويًا عبر PowerShell: يعرض `Get-VpnConnection` الأسماء، ويزيل `Remove-VpnConnection -Name "the name"` واحدًا منها ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)).

## Mac

1. افتح **إعدادات النظام** وانقر **VPN** على اليسار. أوقف المفتاح.
2. لإزالته، انقر «i» بجانبه، ثم **إزالة التكوين** ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)). ويوجد خيار **الاتصال عند الطلب** (Connect on demand) في الصفحة نفسها: أوقفه إذا عاد VPN للعمل.
3. ملف التعريف: **إعدادات النظام ← عام ← إدارة الجهاز**، اختره وأزله ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).
4. التطبيق: شغّل أداة إلغاء التثبيت الخاصة به إن وجدت، أو اسحبه من **التطبيقات** إلى سلة المهملات ([Apple](https://support.apple.com/en-us/102610)).

## لا يوجد إنترنت بعد VPN

قد يترك VPN إعداد وكيل (proxy) أو DNS خلفه. أعد تشغيل الكمبيوتر أولًا، ثم انظر هنا. على كمبيوتر العمل قد تكون هذه الإعدادات موجودة عن قصد.

- **Windows، الوكيل (proxy).** **الإعدادات ← الشبكة والإنترنت ← الوكيل**: اضغط **إعداد** بجانب **استخدام خادم وكيل**، وأوقفه ثم اضغط **حفظ**. افعل الشيء نفسه مع **استخدام برنامج نصي للإعداد** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)).
- **Windows، DNS.** **الإعدادات ← الشبكة والإنترنت ← Wi-Fi** أو **Ethernet**، افتح شبكتك، واضغط **تحرير** بجانب **تعيين IP**، واختر **تلقائي (DHCP)** ثم اضغط **حفظ** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)). دوّن القيم القديمة أولًا.
- **Mac، الوكيل (proxy).** **إعدادات النظام ← الشبكة**، اتصالك، **التفاصيل ← الخوادم الوكيلة**: أوقف الخوادم الوكيلة التي لم تضبطها بنفسك، ثم اضغط **موافق**.
- **Mac، DNS.** في نافذة **التفاصيل** نفسها، ثم **DNS**: حدّد الخادم الذي لم تضفه واضغط زر الناقص ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac)).

## إذا كان VPN هو Proxy Workbench

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

- **Disconnect** (قطع الاتصال) يعيد إعدادات الإنترنت التي غيّرها التطبيق.
- بعد حدوث تعطل، شغّل التطبيق مجددًا. إذا قال إن الإعدادات لم تُستعَد، فاضغط **Details** (التفاصيل)، ثم **Restore the settings** (استعادة الإعدادات).
- هل شغّلت DNS المشفّر للكمبيوتر بالكامل؟ اضغط **Put the previous settings back** (إعادة الإعدادات السابقة).
- لإزالة كل شيء، اتبع [إزالة التطبيق](remove-the-app.ar.md).

لا يعيد التطبيق سوى التغييرات التي أجراها بنفسه. وما تركه أي VPN آخر عليك إزالته يدويًا كما هو موضح أعلاه.

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
