---
layout: guide
lang: fa
title: "Xbox از طریق VPN: نقطهٔ اتصال، کابل یا روتر"
description: "کنسول Xbox تنظیم پروکسی ندارد. روش‌های عملی: نقطهٔ اتصال Windows، کابل از رایانه یا روتر."
entrance: open
order: 19
---

# Xbox از طریق VPN: نقطهٔ اتصال، کابل یا روتر

[English](xbox.md)

کنسول‌های Xbox Series X|S و Xbox One در منوی شبکهٔ خود تنظیم پروکسی ندارند. در مسیر Settings → General → Network settings → Advanced settings فقط IP، DNS، نشانی MAC جایگزین، درگاه جایگزین و برچسب‌های QoS وجود دارند. نمی‌توان نشانی و درگاه یک گوشی یا رایانه را وارد کرد. از یک رایانهٔ Windows با VPN روی کل رایانه، یا از روتر استفاده کنید.

**چه چیزی نیاز دارید:** یک Xbox Series X|S یا Xbox One و یک رایانهٔ Windows با Proxy Workbench یا یک روتر با سرور خودتان.

**دکمهٔ موردنیاز: Entire computer (کل رایانه)**

## نقطهٔ اتصال همراه در رایانهٔ Windows

برنامهٔ رایانه هنوز به زبان فارسی در دسترس نیست و انگلیسی را نشان می‌دهد. بنابراین نام دکمه‌های آن اینجا به انگلیسی و معنایشان داخل پرانتز آمده است.

1. Proxy Workbench را در Windows باز کنید و در سمت چپ **Internet** (اینترنت) را انتخاب کنید. هنوز برنامه را ندارید؟ [آن را بارگیری کنید](https://proxyworkbench.com/download.fa.html) و [با خیال آسوده بازش کنید](../program/download-warnings.md#if-your-system-warns-about-a-download). **Connect** (اتصال) را بزنید.
2. **All ways and settings** (همهٔ روش‌ها و تنظیمات) را باز کنید و **Entire computer** (کل رایانه) را روشن کنید. وقتی Windows اجازه خواست **Yes** (بله) را بزنید و منتظر **All browsers and apps** (همهٔ مرورگرها و برنامه‌ها) بمانید. راهنمای [انتخاب کنید چه چیزهایی از VPN بگذرند](whole-computer.fa.md) را ببینید.
3. در Windows مسیر Settings → Network & internet → Mobile hotspot (تنظیمات ← شبکه و اینترنت ← نقطهٔ اتصال همراه) را باز کنید. اتصال اینترنتی را که می‌خواهید به اشتراک بگذارید انتخاب کنید، Wi-Fi را بردارید، نام و گذرواژهٔ شبکه را یادداشت کنید و Mobile hotspot را روشن کنید.
4. در Xbox دکمهٔ Xbox را بزنید، مسیر Profile & system → Settings → General → Network settings را باز کنید و به آن شبکهٔ Wi-Fi ساخته‌شده توسط Windows وصل شوید.

در بعضی نسخه‌های Windows، نقطهٔ اتصال همراه به‌جای تونل VPN، کارت شبکهٔ فیزیکی Wi-Fi یا Ethernet را مستقیم به اشتراک می‌گذارد. بررسی کنید آیا فروشگاه یا برنامه‌های Xbox کشور VPN را می‌بینند؛ اگر Xbox هنوز نشانی یا منطقهٔ عادی شما را نشان می‌دهد، از روش کابل Ethernet یا روتر در پایین استفاده کنید.

<a id="ethernet-cable-from-a-windows-computer"></a>

## کابل Ethernet از رایانهٔ Windows

1. کنسول Xbox را با کابل Ethernet به رایانهٔ Windows وصل کنید. گزینهٔ **Entire computer** (کل رایانه) را در Proxy Workbench روشن نگه دارید.
2. در Windows کلیدهای Win+R را بزنید، `ncpa.cpl` تایپ کنید و Enter بزنید. Properties کارت شبکهٔ فعال VPN را باز کنید، به زبانهٔ Sharing بروید، به سایر کاربران شبکه اجازه دهید از طریق اتصال اینترنت این رایانه وصل شوند و کارت شبکهٔ Ethernet متصل به Xbox را انتخاب کنید.
3. در Xbox مسیر Profile & system → Settings → General → Network settings → Advanced settings را باز کنید. IP settings و DNS settings را روی Automatic بگذارید.

## روتر

این مطمئن‌ترین راه برای Xbox است و رایانه می‌تواند خاموش بماند. به [سرور خودتان](i-have-a-key.fa.md) نیاز دارید. در Proxy Workbench مسیر **All ways and settings → Connect a phone, a TV, a console or a router** (همهٔ روش‌ها و تنظیمات ← اتصال گوشی، تلویزیون، کنسول یا روتر) ← **Router** (روتر) را باز کنید و یک فایل برای WireGuard یا OpenClash ذخیره کنید. راهنماهای [تلویزیون، کنسول یا روتر](tv-console-router.fa.md) و [راه‌اندازی روتر](../phone/other-devices.md#router) را ببینید.

اگر یک رایانهٔ Linux همیشه روشن با Docker دارید که با کابل Ethernet به روتر وصل است، می‌توانید از [VPN برای کل خانه](home-gateway.fa.md) هم استفاده کنید: IP، دروازه و DNS کنسول Xbox را بدون تغییر روتر روی آن کانتینر بگذارید. برای بازی آنلاین و گفت‌وگوی صوتی روی UDP، سرور خودتان همچنان از سرور رایگان بهتر است.

## Xbox Cloud Gaming

طبق [نیازهای Microsoft](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming)، بازی ابری به سرعت بارگیری حداقل 20 Mbps (تا 18 Mbps برای 1080p و تا 30 Mbps برای 1440p)، تأخیر کم و اتلاف بستهٔ کم روی Ethernet یا Wi-Fi با فرکانس 5 GHz نیاز دارد. در رایانه بخش [سرعت و نشانی](check-connection.fa.md) را بررسی کنید؛ در Android مسیر **بیشتر ← بازی و تماس** و **بیشتر ← سرعت و آدرس** ([Android](phone-android.fa.md)) را باز کنید. سرورهای رایگان به‌ندرت جریان پایداری نگه می‌دارند؛ از [سرور خودتان](i-have-a-key.fa.md) استفاده کنید.

## چطور بفهمید کار می‌کند

در Xbox گزینهٔ Test network connection را اجرا کنید و فروشگاه یا یک برنامهٔ ویدیویی را باز کنید: باید کشور VPN را ببیند.

## چه چیزهایی عبور می‌کنند و چطور برگردید

- از طریق تونل Windows یا روتر، فروشگاه، ویدیو و بارگیری‌ها از VPN می‌گذرند؛ بازی آنلاین و صدای روی UDP با سرور خودتان روی روتر بهتر کار می‌کنند.
- وقتی کارتان تمام شد، Mobile hotspot یا اشتراک‌گذاری اینترنت را در Windows خاموش کنید و Xbox را دوباره به Wi-Fi خانه وصل کنید.

## اگر کار نکرد

- **Xbox نشانی عادی شما را می‌بیند.** نقطهٔ اتصال همراه Windows از کنار VPN عبور کرده است: از اشتراک‌گذاری کابل Ethernet یا روتر استفاده کنید.
- **بازی آنلاین یا گفت‌وگوی صوتی کار نمی‌کند.** اغلب به دلیل UDP یا NAT روی سرور رایگان است: سرور دیگری یا سرور خودتان روی روتر را امتحان کنید.
- **پس از کشیدن کابل اینترنت نیست.** Xbox را با IP و DNS خودکار دوباره به Wi-Fi خانه وصل کنید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
