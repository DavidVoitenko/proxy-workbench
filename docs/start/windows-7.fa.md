---
layout: guide
lang: fa
title: "Windows 7: اشتراک‌گذاری VPN از یک رایانهٔ جدیدتر"
description: "ترافیک مرورگر رایانهٔ Windows 7 را از راه Proxy Workbench در یک رایانهٔ جدیدتر خانه عبور دهید."
entrance: open
order: 40
---

# Windows 7: اشتراک‌گذاری VPN از یک رایانهٔ جدیدتر

[English](windows-7.md)

Proxy Workbench روی Windows 7 اجرا نمی‌شود، بنابراین یک رایانهٔ قدیمی‌تر با Windows 7 می‌تواند به‌جای آن از VPN یک رایانهٔ جدیدتر در همان شبکهٔ خانگی استفاده کند.

برنامهٔ رایانه هنوز به زبان فارسی در دسترس نیست و انگلیسی را نشان می‌دهد. بنابراین نام دکمه‌های آن اینجا به انگلیسی و معنایشان داخل پرانتز آمده است.

1. روی یک رایانهٔ جدیدتر Windows، macOS یا Linux در همان شبکهٔ خانگی، Proxy Workbench را باز کنید، به **Internet** (اینترنت) بروید و **Connect** (اتصال) را بزنید.
2. **All ways and settings → Connect a phone, a TV, a console or a router → TV and console → Console, or a TV with a proxy setting** (همهٔ روش‌ها و تنظیمات ← اتصال گوشی، تلویزیون، کنسول یا روتر ← تلویزیون و کنسول ← کنسول یا تلویزیون دارای تنظیمات پروکسی) را باز کنید، سپس **Show the address and the port** (نمایش نشانی و درگاه) را بزنید. **Address** (نشانی) و **Port** (درگاه) را یادداشت کنید (معمولاً `8888`، `8080` یا `3128`).
3. رایانهٔ Windows 7 را به همان روتر خانگی وصل کنید (با Wi-Fi یا کابل، نه به شبکهٔ مهمان).
4. در Windows 7، مسیر **Control Panel → Network and Internet → Internet Options → Connections → LAN settings** را باز کنید.
5. **Use a proxy server for your LAN** را تیک بزنید، **Address** و **Port** رایانهٔ جدیدتر را وارد کنید، **Bypass proxy server for local addresses** را تیک بزنید و دو بار روی **OK** بزنید.
6. یک صفحهٔ وب را روی Windows 7 باز کنید (ممکن است بار اول باز نشود)، روی رایانهٔ جدیدتر **Yes, allow** (بله، اجازه بده) را بزنید و صفحه را دوباره بارگذاری کنید.

[Microsoft به‌روزرسانی‌های امنیتی Windows 7 را در ژانویهٔ ۲۰۲۰ متوقف کرد](https://learn.microsoft.com/en-us/lifecycle/products/windows-7). از Windows 7 برای بانکداری آنلاین، گذرواژهٔ ایمیل یا حساب‌های حساس استفاده نکنید و اطلاعات ورود را از راه سرورهای رایگان افراد ناشناس نفرستید ([چقدر امن است؟](is-it-safe.fa.md)).

بعضی برنامه‌ها تنظیمات پروکسی LAN در Windows را نادیده می‌گیرند. در Firefox گزینهٔ **Use system proxy settings** را انتخاب کنید یا همان نشانی و درگاه را وارد کنید. وقتی رایانهٔ جدیدتر خاموش است یا اشتراک‌گذاری متوقف می‌شود، تیک **Use a proxy server for your LAN** را در Windows 7 بردارید تا دوباره به اینترنت برسد.

## اگر کار نکرد

- **رایانهٔ جدیدتر اجازه نمی‌خواهد.** مطمئن شوید هر دو رایانه به همان شبکهٔ غیرمهمان وصل هستند. اگر دیوار آتش رایانهٔ جدیدتر دربارهٔ اتصال‌های ورودی پرسید، اجازه دهید.
- **کار می‌کرد و پس از راه‌اندازی دوباره متوقف شد.** ممکن است روتر نشانی تازه‌ای به رایانهٔ جدیدتر داده باشد. صفحه را ببینید و نشانی را در Windows 7 به‌روز کنید.
- **پس از توقف اینترنت نیست.** تیک **Use a proxy server for your LAN** را در **LAN settings** در Windows 7 بردارید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
