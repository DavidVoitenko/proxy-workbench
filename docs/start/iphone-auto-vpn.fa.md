---
layout: guide
lang: fa
title: "شروع خودکار VPN در iPhone: Wi-Fi ناآشنا و برنامه‌های دلخواه"
description: "چگونه با Shortcuts، قابلیت Connect On Demand و پروفایل پیکربندی ما، VPN را در iPhone خودکار روشن کنید."
entrance: open
order: 14.1
---

# شروع خودکار VPN در iPhone: Wi-Fi ناآشنا و برنامه‌های دلخواه

[English](iphone-auto-vpn.md)

بدون رایانه، iPhone شما می‌تواند با کمک برنامهٔ **Shortcuts** شرکت Apple ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) و [Karing](https://apps.apple.com/app/id6472431552)، هنگام باز کردن یک برنامهٔ دلخواه یا خروج از Wi-Fi خانه، VPN را خودکار روشن کند. برای اینکه VPN همیشه روشن بماند، از **Connect On Demand** سیستم iOS استفاده کنید ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).

## با یک برنامهٔ دلخواه

Hiddify هیچ فرمانی برای Shortcuts ندارد که تونلش را از بیرون برنامه روشن کند، بنابراین از **Karing** استفاده کنید. اول یک بار داخل Karing دستی وصل شوید تا iOS پیکربندی VPN را ذخیره کند.

1. برنامهٔ **Shortcuts** را باز کنید و به تب **Automation** بروید.
2. **+** را بزنید و **App** را انتخاب کنید.
3. برنامهٔ موردنظرتان را برگزینید، گزینهٔ **Is Opened** را نگه دارید، **Run Immediately** را انتخاب کنید و **Next** را بزنید.
4. **New Blank Automation** را بزنید، **Karing** را جست‌وجو کنید، فرمان کلید VPN آن را اضافه کنید و کلید **ON** را روشن بگذارید.
5. **Done** را بزنید. برای اینکه هنگام بستن برنامه، VPN خاموش شود، اتوماسیون دومی با **Is Closed** و کلید خاموش بسازید.

در بعضی نسخه‌های iOS، ممکن است کلید Shortcuts در Karing وضعیت را به‌درستی به‌روزرسانی نکند: در این صورت سپر را مستقیم داخل Karing بزنید.

## در Wi-Fi ناآشنا

Shortcuts به‌جای هر Wi-Fi ناشناس، روی شبکه‌های نام‌گذاری‌شده فعال می‌شود؛ پس شبکهٔ خانه را هدف بگیرید:

1. در **Shortcuts**، مسیر **Automation → + → Wi-Fi** را باز کنید ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)).
2. شبکهٔ خانه را انتخاب کنید، قطع شدن از آن را برگزینید، **Run Immediately** را انتخاب کنید و فرمان **Karing** را برای روشن کردن VPN اضافه کنید.
3. اتوماسیون دومی بسازید که وقتی به شبکهٔ خانه وصل شدید، **Karing** را خاموش کند.

برای اینکه VPN همیشه وصل بماند، **Settings → VPN** را باز کنید، روی «i» کنار **Karing** بزنید و **Connect On Demand** را روشن کنید (یا داخل Karing گزینهٔ **Always keep connected** را بزنید).

اگر VPN مدام خودش روشن می‌شود و می‌خواهید متوقفش کنید، [چگونه هر VPN را خاموش یا حذف کنید](turn-off-vpn.fa.md) را ببینید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
