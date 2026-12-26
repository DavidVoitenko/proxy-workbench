---
layout: guide
lang: ar
title: "الانتقال من تطبيق VPN آخر"
description: "انقل روابط الخوادم المتوافقة والاشتراكات واستثناءات المواقع إلى Proxy Workbench."
entrance: both
order: 4.5
---

# الانتقال من تطبيق VPN آخر

[English](move-from-another-app.md)

أنت تنتقل إلى Proxy Workbench من تطبيق VPN أو بروكسي آخر وتريد جلب خوادمك وقوائم مواقعك معك من دون قطع اتصالك.

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

**ما الذي ينتقل:** الروابط (`vless://` و`vmess://` و`ss://` بما فيها Outline، و`trojan://` و`hysteria2://` و`tuic://` و`anytls://` و`wireguard://` و`vpn://` من AmneziaVPN)، واشتراكات `https://`، وClash/Mihomo YAML، وsing-box JSON، وXray/V2Ray JSON، وSIP008 JSON، وملفات WireGuard/AmneziaWG `.conf`، وقوائم Base64 و`.pwopen`.

**ما الذي لا ينتقل:** OpenVPN (`.ovpn`)، وIKEv2، وSoftEther، وتطبيقات VPN المدفوعة المغلقة التي تسجّل الدخول بالبريد الإلكتروني وكلمة المرور فقط. إذا كان المزوّد يوفّر ملف WireGuard `.conf` في لوحة حسابك، فيمكنك استيراد ذلك الملف بدلًا من ذلك.

1. في تطبيقك القديم (مثل Hiddify أو v2rayN أو Nekobox أو Clash أو Outline أو WireGuard أو AmneziaVPN)، انسخ روابط الخوادم أو رابط الاشتراك، أو صدّر ملف الإعدادات. احتفظ بمفاتيحك خاصة.
2. اقطع الاتصال وأغلق تطبيق VPN القديم حتى لا يتعارض التطبيقان ([كيفية إيقاف أو إزالة أي VPN](turn-off-vpn.ar.md)).
3. افتح Proxy Workbench، وانتقل إلى **Internet** (الإنترنت) واضغط **I have my own proxy** (لديّ بروكسي خاص بي).
4. الصق الروابط أو اشتراك `https://`، أو اضغط **What else fits → Open the file** (ما الذي يناسب أيضًا ← فتح الملف) لتحميل ملف `.conf` أو YAML أو JSON. وعلى Android افتح **المزيد ← خادمي أو بروكسي**، ثم الصق، أو اختر **مسح رمز QR** أو **فتح ملف**.
5. اضغط **Check and connect** (فحص واتصال). إذا كانت لديك استثناءات لمواقع تتصل مباشرةً (مثل تطبيق البنك)، فأضفها ضمن **All ways and settings → Choose which sites go through the connection → Everything except** (كل الطرق والإعدادات ← اختيار المواقع التي تمر عبر الاتصال ← الكل ما عدا) ([اختر ما يمر عبر VPN](whole-computer.ar.md)).

## إذا لم يعمل

- **لا يتعرف التطبيق على الملف.** ملفات `.ovpn` وIKEv2 وSoftEther غير مدعومة في محركنا. تحقق مما إذا كان مزوّدك يوفّر تصديرًا بصيغة VLESS أو Shadowsocks أو WireGuard.
- **لا يستجيب أي خادم.** تأكد أن تطبيق VPN القديم متوقف تمامًا وأن مفتاحك لم تنتهِ صلاحيته ([توصيل خادمك الخاص](i-have-a-key.ar.md)).
- **نقل Proxy Workbench نفسه إلى كمبيوتر آخر.** استخدم [الانتقال إلى كمبيوتر جديد](new-computer.ar.md) بدلًا من ذلك.

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
