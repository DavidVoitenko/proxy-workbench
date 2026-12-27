---
layout: guide
lang: fa
title: "چگونه هر VPN را خاموش یا حذف کنیم"
description: "یک VPN را در iPhone، Android، Windows یا Mac خاموش یا پاک کنید و اگر اینترنت قطع شد آن را برگردانید."
entrance: both
order: 6
---

# چگونه هر VPN را خاموش یا حذف کنیم

[English](turn-off-vpn.md)

خاموش کردن VPN آن را روی دستگاه نگه می‌دارد. حذف کردن آن را پاک می‌کند. اشتراک پولی در هر دو حالت ادامه می‌یابد: ببینید [چگونه آن را لغو کنید](cancel-vpn-subscription.fa.md). دستگاه متعلق به محل کار یا مدرسه است؟ اول از کسانی که آن را مدیریت می‌کنند بپرسید.

## iPhone و iPad

1. مسیر **Settings → General → VPN & Device Management** را باز کنید.
2. برای خاموش کردن VPN، اتصال آن را همان‌جا قطع کنید.
3. برای حذف آن، روی «i» کنارش بزنید، سپس **Delete VPN** را بزنید و تأیید کنید ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)).
4. برنامهٔ VPN را هم پاک کنید: انگشتتان را روی آیکونش نگه دارید، **Remove App** را انتخاب کنید و پاکش کنید ([Apple](https://support.apple.com/en-us/101550)).

## VPN در iPhone خودش روشن می‌شود

- **Connect On Demand.** روی «i» کنار VPN بزنید. اگر **Connect On Demand** را دیدید، خاموشش کنید.
- **برنامه.** یک برنامهٔ VPN ممکن است خودش دوباره VPN را اضافه کند. اتصال خودکار را درون آن خاموش کنید یا برنامه را پاک کنید.
- **یک پروفایل.** در **Settings → General → VPN & Device Management** روی پروفایلی که نمی‌خواهید بزنید، سپس **Delete Profile** را بزنید و iPhone را دوباره راه‌اندازی کنید. تنظیمات و برنامه‌هایی که همراه پروفایل آمده‌اند هم پاک می‌شوند ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).

## Android

1. مسیر **تنظیمات ← شبکه و اینترنت ← VPN** را باز کنید. نام‌ها در گوشی‌های مختلف فرق دارند: اگر پیدایش نکردید، در تنظیمات عبارت «VPN» را جست‌وجو کنید.
2. روی چرخ‌دنده کنار VPN بزنید. VPN را خاموش کنید. اگر **VPN همیشه‌روشن** روشن است، آن را هم خاموش کنید.
3. برای حذف آن، روی **فراموش کردن** بزنید ([Google](https://support.google.com/android/answer/9089766)).
4. همراه یک برنامه آمده است؟ در **Google Play** روی عکس پروفایلتان، **مدیریت برنامه‌ها و دستگاه**، **مدیریت** بزنید، برنامه را انتخاب کنید و **حذف نصب** را بزنید ([Google](https://support.google.com/googleplay/answer/13627402)).

## Windows

1. برای خاموش کردنش، آیکون شبکه را در نوار وظیفه انتخاب کنید و VPN را خاموش کنید. همان VPNها در **تنظیمات ← شبکه و اینترنت ← VPN** هم هستند ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)).
2. VPN با برنامهٔ خودش: **تنظیمات ← برنامه‌ها ← برنامه‌های نصب‌شده** را باز کنید، آن را پیدا کنید، سه نقطه را بزنید و **حذف نصب** را انتخاب کنید ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)).
3. اتصالی که دستی به Windows اضافه شده را می‌توان در PowerShell حذف کرد: `Get-VpnConnection` نام‌ها را نشان می‌دهد و `Remove-VpnConnection -Name "the name"` یکی را حذف می‌کند ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)).

## Mac

1. **تنظیمات سیستم** را باز کنید و در سمت چپ روی **VPN** کلیک کنید. کلید را خاموش کنید.
2. برای حذفش، روی «i» کنارش کلیک کنید و سپس **Remove Configuration** را بزنید ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)). گزینهٔ **Connect on demand** در همان صفحه است: اگر VPN برمی‌گردد آن را خاموش کنید.
3. یک پروفایل: **تنظیمات سیستم ← عمومی ← مدیریت دستگاه**، آن را انتخاب و حذف کنید ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).
4. برنامه: اگر حذف‌کننده دارد آن را اجرا کنید، وگرنه آن را از **Applications** به Trash بکشید ([Apple](https://support.apple.com/en-us/102610)).

## پس از VPN اینترنت قطع است

ممکن است یک VPN تنظیم پروکسی یا DNS را جا گذاشته باشد. اول رایانه را دوباره راه‌اندازی کنید، سپس اینجا را ببینید. در رایانهٔ کاری ممکن است این تنظیمات عمداً آنجا باشند.

- **Windows، پروکسی.** **تنظیمات ← شبکه و اینترنت ← پروکسی**: کنار **استفاده از سرور پروکسی** روی **تنظیم** بزنید، آن را خاموش کنید و **ذخیره** را بزنید. همین کار را برای **استفاده از اسکریپت راه‌اندازی** هم انجام دهید ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)).
- **Windows، DNS.** **تنظیمات ← شبکه و اینترنت ← Wi-Fi** یا **Ethernet**، شبکه‌تان را باز کنید، کنار **تخصیص IP** روی **ویرایش** بزنید، **خودکار (DHCP)** را انتخاب کنید و **ذخیره** را بزنید ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)). اول مقادیر قبلی را یادداشت کنید.
- **Mac، پروکسی.** **تنظیمات سیستم ← شبکه**، اتصال شما، **جزئیات ← پروکسی‌ها**: پروکسی‌هایی را که خودتان تنظیم نکرده‌اید خاموش کنید و **تأیید** را بزنید.
- **Mac، DNS.** همان **جزئیات** و سپس **DNS**: سروری را که خودتان اضافه نکرده‌اید انتخاب کنید و دکمهٔ منفی را بزنید ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac)).

## اگر VPN همان Proxy Workbench بوده است

برنامهٔ رایانه هنوز به زبان فارسی در دسترس نیست و انگلیسی را نشان می‌دهد. بنابراین نام دکمه‌های آن اینجا به انگلیسی و معنایشان داخل پرانتز آمده است.

- **Disconnect** (قطع اتصال) تنظیمات اینترنتی را که برنامه تغییر داده برمی‌گرداند.
- پس از متوقف شدن ناگهانی برنامه، برنامه را دوباره اجرا کنید. اگر نوشت تنظیمات برنگشته است، **Details** (جزئیات) و سپس **Restore the settings** (برگرداندن تنظیمات) را بزنید.
- آیا DNS رمزگذاری‌شده را برای کل رایانه روشن کرده‌اید؟ **Put the previous settings back** (برگرداندن تنظیمات قبلی) را بزنید.
- برای پاک کردن همه‌چیز، [حذف برنامه](remove-the-app.fa.md) را دنبال کنید.

برنامه فقط تغییرات خودش را برمی‌گرداند. هرچه VPN دیگری جا گذاشته باشد، طبق مراحل بالا دستی پاک می‌کنید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
