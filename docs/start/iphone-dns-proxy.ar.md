---
layout: guide
lang: ar
title: "DNS مشفّر في ملف واحد وبروكسي Wi-Fi في سطر واحد"
description: "ما يقدّمه Proxy Workbench حاليًا لـ iPhone من دون تطبيق: ملف تعريف DNS مشفّر وبروكسي Wi-Fi تلقائي في سطر واحد."
entrance: open
order: 14.6
---

# DNS مشفّر في ملف واحد وبروكسي Wi-Fi في سطر واحد

[English](iphone-dns-proxy.md)

الخياران موجودان بالفعل في Proxy Workbench ويعملان عبر كمبيوتر على شبكة Wi-Fi نفسها: يُقدَّم ملف تعريف DNS المشفّر من الطرفية، بينما يوجد بروكسي Wi-Fi في سطر واحد داخل تطبيق سطح المكتب مباشرةً. ولا يغني أي منهما عن VPN كامل خارج شبكة Wi-Fi المنزلية.

## DNS مشفّر في ملف واحد (iOS 14 وأحدث)

يشفّر ملف `.mobileconfig` طلبات DNS عبر Cloudflare (`cloudflare`) أو Google (`google`) أو Quad9 (`quad9`) أو AdGuard (`adguard`). وهو ليس VPN: فهو يخفي استعلامات DNS من الحجب البسيط فقط ولا يغيّر عنوان IP الخاص بك ([بروكسي أو VPN أو Tor أو DNS](vpn-proxy-tor-dns.ar.md)).

1. في طرفية على الكمبيوتر، شغّل:

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   يمكنك استبدال `cloudflare` بـ `google` أو `quad9` أو `adguard`.
2. امسح رمز QR بكاميرا iPhone على شبكة Wi-Fi نفسها وافتح الصفحة في **Safari** (لن تثبّت المتصفحات الأخرى الملف). التحذير بشأن شهادة الكمبيوتر متوقع: تابع فقط إذا كان العنوان مطابقًا.
3. اضغط **Download the setting** (تنزيل الإعداد) ثم **السماح**.
4. خلال 8 دقائق، افتح **الإعدادات ← تم تنزيل ملف التعريف** (Profile Downloaded) واضغط **تثبيت** ([Apple](https://support.apple.com/102400)).

لإزالة الملف لاحقًا، افتح **الإعدادات ← عام ← إدارة الجهاز وVPN** واضغط **إزالة ملف التعريف** ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)). لا يوجد زر في تطبيق سطح المكتب أو تنزيل مباشر لملف `.mobileconfig` على الموقع حتى الآن، بل يعمل من الطرفية فقط في الوقت الحالي. تفاصيل أكثر: [توصيل الهواتف من الكمبيوتر](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone).

## بروكسي في سطر واحد عبر Wi-Fi

يوجّه هذا الخيار Safari ومعظم تطبيقات iPhone عبر اتصال Proxy Workbench على الكمبيوتر من دون تثبيت أي تطبيق على iPhone ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)).

1. على الكمبيوتر، افتح **Internet** (الإنترنت)، واضغط **Connect** (اتصال) وانتظر ظهور **You are connected** (أنت متصل).
2. اضغط **All ways and settings** (كل الطرق والإعدادات) ← **Connect a phone, a TV, a console or a router** (توصيل هاتف أو تلفاز أو جهاز ألعاب أو موجّه) ← **iPhone** ← **Without apps, over this Wi-Fi** (من دون تطبيقات، عبر شبكة Wi-Fi هذه). (من الطرفية: `proxy-workbench unblock share --wifi`.)
3. امسح رمز QR على iPhone واضغط **Copy the address** (نسخ العنوان).
4. افتح **الإعدادات ← Wi-Fi**، واضغط علامة «i» بجانب شبكتك، وافتح **تكوين الخادم الوكيل** (Configure Proxy) في الأسفل، واختر **تلقائي**، والصق العنوان في **عنوان URL** واضغط **حفظ**.
5. عُد إلى صفحة الهاتف واضغط **Check** (فحص).

**القيود:** يعمل فقط ما دام الكمبيوتر قيد التشغيل على شبكة Wi-Fi نفسها (لا يوجد بروكسي سطر واحد عن بُعد من دون كمبيوتر قريب). تمر المكالمات والألعاب والبريد وبعض تطبيقات المراسلة خارج الكمبيوتر. عند الانتهاء، أعد **تكوين الخادم الوكيل** إلى **إيقاف**، وإلا ستتعطّل المواقع عندما يكون الكمبيوتر مغلقًا. تفاصيل أكثر: [توصيل iPhone: ثلاث طرق](phone-iphone.ar.md#2-من-دون-تطبيقات-عبر-شبكة-wi-fi-هذه).

إذا كان الكمبيوتر يستخدم خوادم مجانية، فإن غرباء يديرونها ويرون المواقع التي تفتحها. لا تكتب كلمات المرور ولا تفتح مصرفك عبرها.

هل هناك شيء لا يعمل؟ اسأل مساعدًا بالذكاء الاصطناعي أو راسل المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
