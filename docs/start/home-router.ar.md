---
layout: guide
lang: ar
title: "جهّز ملف موجّه لخادم VPN الخاص بك"
description: "أنشئ ملف WireGuard لست عائلات من الموجّهات أو ملف VLESS لـ OpenClash. تحقّق من الملف بلا إنترنت واحتفظ بطريقة للتراجع."
entrance: open
order: 34.1
---

# جهّز ملف موجّه لخادم VPN الخاص بك

[English](home-router.md)

تحتاج إلى [خادمك الخاص](own-server.ar.md) وملف عميل منفصل للموجّه. لا تستخدم عميل WireGuard نفسه على هاتف في الوقت ذاته. أبقِ القوائم العامة المجانية بعيدًا عن الموجّه. يأخذ الأمر ملفًا محليًا واحدًا ولا يستطيع التحقق ممن يملك الخادم.

## جهّز الملف

1. **احفظ نسخة احتياطية على كمبيوترك أولًا.** سجّل DNS الحالي والمسارات وقواعد الأجهزة وإعدادات VPN. حافظ على اتصال سلكي بالموجّه أثناء الاختبار. استخدم اسم ملف شخصي جديدًا.
2. على Linux أو macOS مع تثبيت Proxy Workbench، احفظ ملفك الشخصي باسم `input.conf` في مجلد محلي خاص. الحد الأقصى 16 KiB. استخدم ملفًا عاديًا وأبقِ المفتاح خارج سطر الأوامر.
3. اختر اسمًا من العمود الأول أدناه. مثلًا، لـ Keenetic نفّذ:

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. افتح `router-kit/steps.txt` قبل الاستيراد. يفحص البرنامج الملف بلا إنترنت، ويكتب ملف الاستيراد بصلاحيات `0600`، ويترك الموجّه من دون تغيير. اختر مجلدًا جديدًا في كل مرة. أبقِ المجلد والنسخة الاحتياطية خاصّين.

يحتاج WireGuard إلى ملف عميل قياسي يضم واجهة واحدة وقرينًا واحدًا وعنوان IPv4 واحدًا و`AllowedIPs = 0.0.0.0/0`. إذا أدرجت عنوان IPv6، فأضف `::/0` معه. ويمكن لملف IPv4 فقط أن يذكر `::/0` لمنع حركة IPv6 من تجاوز النفق. تُرفض السكربتات ونطاقات البحث وAmneziaWG والمسارات المتداخلة. يكتب البرنامج ملفًا نظيفًا باسم `home.conf` ويحلّله مجددًا. تحقّق من دعم طرازك لـ IPv6 وDNS والحقول الإضافية قبل الاستيراد.

يُستخدم VLESS مع `openwrt` عبر [OpenClash](https://github.com/vernesong/OpenClash) ونواة Mihomo متوافقة. احفظ رابط VLESS واحدًا مع التحقق من شهادة TLS أو Reality في ملف الإدخال. ينتج الأمر ملف `home.yaml`. في OpenClash استخدم **Config Manage → Upload**. تحقّق من إعدادات التوجيه وDNS قبل تفعيله. هذه حزمة منفصلة لـ OpenWrt. لا يقبل أي هدف آخر في الجدول VLESS في هذا الأمر.

## أين تستورد WireGuard

استخدم دليل الشركة المصنّعة لطرازك. إذا كان العميل المذكور أو خيار الاستيراد غير موجود، فتوقف هنا.

| الاسم | الاستيراد والتوجيه |
| --- | --- |
| `openwrt` | [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client) مع [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js). في Network → Interfaces أضف واجهة WireGuard VPN باسم `pwhome`. استخدم Load configuration. تحقّق من منطقة جدار الحماية وإعادة التوجيه وخيار Route Allowed IPs. قد يؤثر المسار الافتراضي في المنزل كله. |
| `keenetic` | [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html) مع WireGuard. في Other connections → WireGuard اختر Import from a file. تحقّق من [الوصول إلى الإنترنت عبر النفق](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) وأولويات الاتصال. |
| `mikrotik` | [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/) مع `wg-import config-file`. ارفع `home.conf` في Files، ثم استخدم أمر الاستيراد الموجود في `steps.txt`. احذف الملف المرفوع بعد الاستيراد. تحقّق من عنوان الواجهة والمسارات وجدار الحماية وsource NAT. الاستيراد وحده لا يوجّه التلفاز. |
| `asus-merlin` | [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog) مع WireGuard Client. في VPN → VPN Client اختر WireGuard، واستورد الملف، واضبط قاعدة الجهاز في VPN Director. |
| `gl-inet` | [GL.iNet firmware 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). في VPN → WireGuard Client أضف ملفًا شخصيًا يدويًا وارفع الملف. اختر الملف الشخصي والأجهزة في VPN Dashboard. |
| `fritzbox` | [FRITZ!OS مع استيراد مزوّد WireGuard](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). في Internet → Permit Access → VPN (WireGuard) أضف اتصال شبكة. اختر إعدادًا موجودًا للطرف البعيد واستورد الملف. تحقّق من الأجهزة التي ستستخدمه. |

## الفحص والتراجع

قبل التفعيل، تحقّق من DNS وIPv6 وخيار حجب الحركة عند انقطاع النفق. وإلا فقد يرسل الموجّه الحركة مباشرة. إن أمكن، ابدأ بجهاز واحد. [افحص عنوانه](check-connection.ar.md) وتأكد من أن صفحة جديدة تتوقف عن التحميل عندما تفصل خادم VPN.

للتراجع، أزل قاعدة الجهاز الجديدة، وعطّل الملف الشخصي الجديد واحذفه، ثم أعد المسارات وجدار الحماية وDNS الأصلية. على OpenWrt، يوقف `ifdown pwhome` الواجهة التي أنشأتها بهذا الاسم فقط. وعلى OpenClash، أوقفه وأعِد ملفه ووضعه السابقين. وعلى MikroTik، تحقّق من اسم الواجهة قبل تعطيلها. كما تعكس استعادة النسخة الاحتياطية الكاملة التغييرات اللاحقة وتعيد تشغيل الموجّه. اقرأ الخطوات المنفصلة في `steps.txt` أولًا.

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
