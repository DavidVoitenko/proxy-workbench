---
layout: guide
lang: ar
title: "إرسال كامل نظام Linux عبر عنوان واحد"
description: "وجّه نظام Linux بأكمله عبر عنوان بروكسي أو خادم واحد مع تجربة أولية وفحص."
entrance: expert
order: 36
---

# إرسال كامل نظام Linux عبر عنوان واحد

[English](linux-whole-system.md)

تترك إعدادات البروكسي في المتصفح أدوات الطرفية والخدمات الخلفية وكثيرًا من تطبيقات Linux تتصل مباشرةً. يمكنك توجيه جهاز Linux بأكمله عبر عنوان واحد باستخدام أمر جاهز وفحص سريع.

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

تعمل الحماية الكاملة (`--device --kill-switch`) بصلاحيات root وتحتاج إلى نواة Linux 5.12 أو أحدث (إضافةً إلى `systemd` للتشغيل التلقائي). يحتفظ كل مستخدم بمفاتيح منفصلة، لذلك أبقِ `sudo` في كل خطوة.

1. ثبّت مكوّن Mihomo لصلاحيات root: `sudo proxy-workbench unblock install`.
2. احفظ عنوانك (بروكسي مثل `socks5://user:pass@host:port` أو `http://...`، أو رابط خادم مثل `vless://...` أو `wireguard://...`): `sudo proxy-workbench unblock add`، ثم الصق السطر واضغط Ctrl+D. لعنوان `host:port` عادي بلا بادئة، أضف `--kind socks5` أو `--kind http`.
3. ابدأ بتجربة مدتها خمس دقائق أولًا حتى يعود كل شيء تلقائيًا إذا فقدت الاتصال:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   عبر SSH، يعثر التطبيق على منفذ SSH ويبقيه متاحًا. إذا تعذر اكتشاف المنفذ، فأضف `--open-port 22`. بعد الفحص، أزِل `--try-minutes 5` (أو استبدل `--own` بـ `--auto --agree` للخوادم العامة).
4. في طرفية ثانية، تحقق من الحالة وعنوان الخروج الظاهر:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. اقطع الاتصال عبر `Ctrl+C` أو `sudo proxy-workbench unblock down`. وللتشغيل التلقائي مع Linux:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

على سطح مكتب Linux بنافذة رسومية، فعّل **Internet → All ways and settings → Entire computer** (الإنترنت ← كل الطرق والإعدادات ← الكمبيوتر بالكامل) بدلًا من ذلك (يحتاج إلى `polkit`/`pkexec`؛ راجع [اختر ما يمر عبر VPN](whole-computer.ar.md)).

## إذا لم يعمل

- **هناك VPN آخر قيد التشغيل (WireGuard أو Tailscale).** يرفض الخيار `--device` العمل حفاظًا على بقاء ذلك النفق سليمًا؛ أوقفه أولًا أو سجّل الدخول عبر SSH مباشر.
- **يقول root إنه لا توجد مفاتيح.** تشغيل `add` من دون `sudo` حفظ المفاتيح لمستخدمك العادي؛ نفّذ `sudo proxy-workbench unblock add`.
- **يجب إبقاء منفذ خدمة وارد مفتوحًا.** أضف `--open-port PORT` (لمنافذ TCP على المضيف نفسه؛ تبقى حاويات Docker محجوبة بواسطة قاطع الاتصال).
- **مزيد من التفاصيل.** راجع [خادم Linux من دون شاشة](../vpn/linux-server.md).

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
