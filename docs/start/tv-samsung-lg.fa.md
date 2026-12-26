---
layout: guide
lang: fa
title: "تلویزیون‌های Samsung و LG از طریق VPN"
description: "هیچ برنامهٔ VPN ما روی Tizen یا webOS نصب نمی‌شود. از دروازهٔ خانگی، یا یک رایانه یا گوشی کنار تلویزیون استفاده کنید."
entrance: open
order: 20.3
---

# تلویزیون‌های Samsung و LG از طریق VPN

[English](tv-samsung-lg.md)

تلویزیون‌های Samsung از Tizen و تلویزیون‌های LG از webOS استفاده می‌کنند. برنامهٔ ما روی آن‌ها نصب نمی‌شود. در تنظیمات شبکهٔ آن‌ها می‌توانید آدرس، ماسک زیرشبکه، دروازه و DNS را وارد کنید ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/)، [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174))، اما منویی برای پروکسی HTTP ندارند و نمی‌توان آدرس و درگاه برنامهٔ ما را آنجا وارد کرد.

## از طریق دروازهٔ خانگی

**چه چیزی نیاز دارید:** یک رایانهٔ Linux که همیشه روشن باشد و با کابل به روتر وصل شود. اول [دروازه را راه‌اندازی کنید](home-gateway.fa.md)؛ چهار عدد لازم برای تلویزیون را نشان می‌دهد.

1. Samsung: مسیر Settings → General (یا Connection) → Network → Network Status → IP Settings را باز کنید. IP setting و DNS setting را روی Enter manually بگذارید.
2. LG با webOS 6 یا جدیدتر: مسیر All Settings → General → Network را باز کنید، اتصال سیمی یا Wi-Fi را انتخاب کنید، سپس Edit (برای Wi-Fi: Advanced Wi-Fi Settings). گزینهٔ Set Automatically را خاموش کنید. در مدل‌های قدیمی‌تر از All Settings → Network یا Connection شروع کنید.
3. آدرس IP، ماسک زیرشبکه، دروازه و DNS را از دروازه وارد کنید و وصل شوید.
4. برای برگشتن به حالت قبل، همه‌چیز را دوباره روی خودکار بگذارید.

همچنین [IPv6 را در روتر بررسی کنید](home-gateway.fa.md#بررسی-ipv6)، وگرنه بخشی از ترافیک از کنار VPN عبور می‌کند.

<a id="through-a-windows-computer"></a>

## از طریق رایانهٔ Windows

برنامهٔ رایانه هنوز به زبان فارسی در دسترس نیست و انگلیسی را نشان می‌دهد. بنابراین نام دکمه‌های آن اینجا به انگلیسی و معنایشان داخل پرانتز آمده است.

تلویزیون به Wi-Fi خود رایانه وصل می‌شود.

1. در Proxy Workbench گزینهٔ **Internet** (اینترنت) را انتخاب کنید، **Connect** (اتصال) را بزنید، **All ways and settings** (همهٔ روش‌ها و تنظیمات) را باز کنید و **Entire computer** (کل رایانه) را روشن کنید. وقتی Windows پرسید، **Yes** (بله) را بزنید.
2. در Windows مسیر Settings → Network & internet → Mobile hotspot (تنظیمات ← شبکه و اینترنت ← نقطهٔ اتصال همراه) را باز و روشن کنید.
3. در تلویزیون به آن شبکهٔ Wi-Fi وصل شوید.

بعضی نسخه‌های Windows اتصال معمولی را بدون VPN به اشتراک می‌گذارند. اگر تلویزیون هنوز کشور عادی شما را نشان می‌دهد، از دروازه یا [کابل از رایانه](xbox.fa.md#ethernet-cable-from-a-windows-computer) استفاده کنید.

## نمایش صفحهٔ رایانه یا گوشی

در این روش ویدیو روی دستگاه شما و از طریق VPN آن پخش می‌شود و تلویزیون فقط تصویر را نشان می‌دهد.

- ساده‌ترین راه، کابل HDMI از رایانه است.
- بدون کابل: در Windows کلیدهای [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display) را بزنید، در Mac از [انعکاس صفحه](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac) استفاده کنید، در گوشی از [انعکاس صفحهٔ Samsung](https://www.samsung.com/us/support/answer/ANS10001896/) یا [انعکاس صفحهٔ LG](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809) استفاده کنید. همهٔ مدل‌ها از همهٔ این روش‌ها پشتیبانی نمی‌کنند.
- کل صفحه را منعکس کنید. دکمهٔ cast داخل ویدیو باعث می‌شود تلویزیون ویدیو را خودش و بدون VPN بارگیری کند.
- Samsung توصیه می‌کند اگر انعکاس صفحه خطای تنظیمات VPN داد، VPN را خاموش کنید. در آن حالت از کابل استفاده کنید. بعضی سرویس‌های پولی اجازهٔ انعکاس صفحه نمی‌دهند.

نقطهٔ اتصال گوشی کمکی نمی‌کند: برنامهٔ گوشی ما VPN را با آدرس و درگاه به اشتراک می‌گذارد و این تلویزیون‌ها جایی برای وارد کردن آن‌ها ندارند.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
