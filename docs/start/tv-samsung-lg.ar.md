---
layout: guide
lang: ar
title: "أجهزة تلفاز Samsung وLG عبر VPN"
description: "لا يتثبّت تطبيق VPN الخاص بنا على Tizen أو webOS. استخدم بوابة منزلية، أو كمبيوتر أو هاتفًا بجانب التلفاز."
entrance: open
order: 20.3
---

# أجهزة تلفاز Samsung وLG عبر VPN

[English](tv-samsung-lg.md)

تعمل أجهزة تلفاز Samsung بنظام Tizen، وأجهزة LG بنظام webOS. لا يمكن تثبيت تطبيقنا عليها. تتيح لك إعدادات الشبكة فيها كتابة العنوان والقناع والبوابة وDNS ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/)، [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174))، لكنها لا تحتوي على قائمة لبروكسي HTTP، لذلك لا يمكن إدخال عنوان ومنفذ من برنامجنا.

## عبر البوابة المنزلية

**ما تحتاج إليه:** كمبيوتر Linux يعمل دائمًا ومتصل بالموجّه عبر كابل. [أعدّ البوابة](home-gateway.ar.md) أولًا؛ فهي تعرض الأرقام الأربعة الخاصة بالتلفاز.

1. Samsung: افتح Settings ← General (أو Connection) ← Network ← Network Status ← IP Settings. اضبط إعداد IP وإعداد DNS على الإدخال اليدوي (Enter manually).
2. LG بنظام webOS 6 أو أحدث: افتح All Settings ← General ← Network، واختر الاتصال السلكي أو Wi-Fi، ثم Edit (لشبكة Wi-Fi: Advanced Wi-Fi Settings). أوقف Set Automatically. في الطرازات الأقدم ابدأ من All Settings ← Network أو Connection.
3. اكتب عنوان IP وقناع الشبكة الفرعية والبوابة وDNS من البوابة ثم اتصل.
4. للعودة، اضبط كل شيء على تلقائي مرة أخرى.

[تحقق أيضًا من IPv6](home-gateway.ar.md#تحقق-من-ipv6) في الموجّه، وإلا سيمر جزء من حركة المرور خارج VPN.

<a id="through-a-windows-computer"></a>

## عبر كمبيوتر Windows

ينضم التلفاز إلى شبكة Wi-Fi الخاصة بالكمبيوتر نفسه.

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

1. في Proxy Workbench اختر **Internet** (الإنترنت)، واضغط **Connect** (اتصال)، وافتح **All ways and settings** (كل الطرق والإعدادات) وشغّل **Entire computer** (الكمبيوتر بالكامل). اضغط **Yes** (نعم) عندما يسأل Windows.
2. في Windows افتح الإعدادات ← الشبكة والإنترنت ← نقطة الاتصال الجوالة (Mobile hotspot) وشغّلها.
3. على التلفاز اتصل بشبكة Wi-Fi تلك.

تشارك بعض إصدارات Windows الاتصال العادي خارج VPN. إذا استمر التلفاز في إظهار بلدك المعتاد، فاستخدم البوابة أو [كابلًا من الكمبيوتر](xbox.ar.md#كابل-ethernet-من-كمبيوتر-windows).

## عرض شاشة الكمبيوتر أو الهاتف

عندها يُشغَّل الفيديو على جهازك عبر VPN الخاص به، ويعرض التلفاز الصورة فقط.

- كابل HDMI من كمبيوتر هو الطريقة الأبسط.
- من دون كابل: من Windows اضغط [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display)، ومن Mac استخدم [عكس الشاشة](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac)، ومن الهاتف استخدم [عكس الشاشة من Samsung](https://www.samsung.com/us/support/answer/ANS10001896/) أو [عكس الشاشة من LG](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809). لا يدعم كل طراز كل طريقة من هذه الطرق.
- اعكس الشاشة كاملة. زر البث داخل الفيديو يجعل التلفاز يحمّل الفيديو بنفسه، خارج VPN.
- تنصح Samsung بإيقاف VPN إذا أظهر عكس الشاشة خطأ في إعدادات VPN. في هذه الحالة استخدم الكابل. لا تسمح بعض الخدمات المدفوعة بعكس الشاشة.

لا تفيد نقطة اتصال الهاتف: تطبيق الهاتف لدينا يشارك VPN عبر عنوان ومنفذ، ولا يوجد في أجهزة التلفاز هذه مكان لكتابتهما.

هل هناك شيء لا يعمل؟ اسأل مساعدًا بالذكاء الاصطناعي أو راسل المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
