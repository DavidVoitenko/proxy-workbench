---
layout: guide
lang: ar
title: "التحكم في Proxy Workbench من الطرفية"
description: "اتصل، وتحقّق من الحالة والمواقع، واقطع الاتصال من دون فتح نافذة التطبيق."
entrance: expert
order: 35
---

# التحكم في Proxy Workbench من الطرفية

[English](terminal-control.md)

تريد الاتصال والتحقق مما إذا كان الموقع يفتح وقطع الاتصال من الطرفية من دون فتح النافذة، أو التحكم في اتصال قيد التشغيل بالفعل.

مع حزمة Python يكون الأمر `proxy-workbench`. ومع مثبّت Windows يكون الأمر `proxy-workbench-cli`.

1. ثبّت مكوّن الاتصال مرة واحدة إذا كان مفقودًا: `proxy-workbench unblock install`. إذا كان التنزيل محجوبًا، فمرّر أرشيف Mihomo محفوظًا أو ملف `.pwopen` باستخدام `--file FILE`.
2. اختياريًا: احفظ مفتاحك أو البروكسي الخاص بك عبر `proxy-workbench unblock add` (الصق السطر واضغط Ctrl+D) أو `proxy-workbench unblock add --file FILE`. تخطَّ هذه الخطوة للوضع التلقائي.
3. اتصل وأبقِ هذه الطرفية مفتوحة:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   أضف `--agree` للسماح بالخوادم العامة من دون سؤال، أو استخدم `--own` لمفاتيحك الخاصة فقط. احذف `--system-proxy` للحصول فقط على بروكسي محلي على `127.0.0.1:PORT` (HTTP وSOCKS5). أضف `--try-minutes 5` لقطع الاتصال تلقائيًا بعد خمس دقائق.
4. في طرفية ثانية، تحقّق من الحالة والمواقع:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   من دون اسم موقع، يختبر `check` خدمات الذكاء الاصطناعي.
5. اقطع الاتصال بالضغط على `Ctrl+C` في الطرفية الأولى، أو شغّل `proxy-workbench unblock down` من طرفية أخرى.
6. للسكربتات، أضف `--json` إلى `up` أو `status` أو `check` أو `down`.

## إذا لم يعمل

- **المكوّن مفقود (`core_missing`).** شغّل `proxy-workbench unblock install` أولًا، أو أضف `--archive FILE` إلى `up`.
- **لا توجد مفاتيح محفوظة.** شغّل `proxy-workbench unblock add` أو مرّر `--auto --agree` إلى `up`.
- **طرفية أخرى لا ترى الاتصال.** مرّر المسار نفسه `--data FOLDER` إلى الأمرين.
- **بقيت إعدادات الشبكة متغيرة بعد تعطّل التطبيق.** شغّل `proxy-workbench unblock recover`.
- **المزيد من الخيارات.** راجع [Everything about the connection](../vpn/connection-control.md) و[A Linux server without a screen](../vpn/linux-server.md).

هل هناك شيء لا يعمل؟ اسأل مساعدًا ذكيًا أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
