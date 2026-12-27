---
layout: guide
lang: fa
title: "VPN رایگان برای Linux بدون ثبت‌نام"
description: "Proxy Workbench را روی Linux با AppImage، نصب با یک دستور یا ترمینال اجرا کنید، با قواعد هر برنامه و پشتیبانی از سرور بدون نمایشگر."
entrance: open
order: 64
---

# VPN رایگان برای Linux بدون ثبت‌نام

[English](free-vpn-linux.md)

Proxy Workbench یک VPN رایگان و متن‌باز (AGPL-3.0-only) برای رایانه‌ها و سرورهای Linux بدون حساب کاربری و بدون تبلیغات است. می‌توانید از AppImage، نصب‌کنندهٔ یک‌دستوره یا ترمینال برای عبور دادن مرورگر، یک برنامه یا کل دستگاه استفاده کنید.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.fa.html">بارگیری Proxy Workbench</a></p>

برنامهٔ رایانه هنوز به زبان فارسی در دسترس نیست و انگلیسی را نشان می‌دهد. بنابراین نام دکمه‌های آن اینجا به انگلیسی و معنایشان داخل پرانتز آمده است.

## چطور در Linux نصب و وصل شویم

1. فایل AppImage مربوط به Linux را از [صفحهٔ بارگیری](https://proxyworkbench.com/download.fa.html) دریافت کنید و آن را با `sha256sum 'FILE'` بررسی کنید. یا با یک دستور نصب کنید: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([جزئیات](connect.fa.md#one-command)).
2. اگر AppImage را مستقیم اجرا می‌کنید، دستور `chmod u+x 'FILE'` را بزنید و اجراش کنید. برنامه در مرورگر شما باز می‌شود.
3. از سمت چپ **Internet** (اینترنت) را انتخاب کنید و **Connect** (اتصال) را بزنید.
4. توضیح نخستین اجرا دربارهٔ سرورهای رایگان را بخوانید و **Got it, connect** (متوجه شدم، وصل شوید) را انتخاب کنید، یا برای رد شدن از آن‌ها **Only without other people’s servers** (فقط بدون سرورهای دیگران) را بزنید.
5. برای ابزارهای ترمینال و برنامه‌هایی که پروکسی سیستم را نادیده می‌گیرند، [**Entire computer** (کل رایانه)](whole-computer.fa.md) را روشن کنید و درخواست `polkit`/`pkexec` را تأیید کنید.

سرورهای رایگان را غریبه‌ها اداره می‌کنند: گذرواژه‌ها، کارهای بانکی و کلیدهای کاری را از راه آن‌ها نفرستید ([چقدر امن است؟](is-it-safe.fa.md)). اگر پنجرهٔ دسکتاپ WireGuard را ترجیح می‌دهید، [WireGuard در Linux با پنجره](wireguard-linux-window.fa.md) را ببینید.

## آیا روی سرور Linux بدون نمایشگر کار می‌کند؟

بله. با هستهٔ 5.12 یا جدیدتر، دستور `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` کل سرور را از راه نشانی خودتان عبور می‌دهد و درگاه SSH را در دسترس نگه می‌دارد. مراحل کامل و تنظیم `systemd`: [ارسال کل Linux از راه یک نشانی](linux-whole-system.fa.md).

## آیا می‌توانم فقط یک برنامهٔ Linux را از راه VPN بفرستم؟

بله. در برنامهٔ رایانه، زیر **Choose which sites go through the connection** (انتخاب اینکه کدام سایت‌ها از اتصال بگذرند) ← **Programs** (برنامه‌ها)، گزینهٔ **Only these programs through the VPN** (فقط این برنامه‌ها از طریق VPN) را انتخاب کنید و **Entire computer** (کل رایانه) را روشن کنید. در ترمینال، `--device --only-app /path/to/program` را بدهید ([جزئیات](whole-computer.fa.md#فقط-بعضی-برنامهها)).

## چطور Proxy Workbench را تمیز حذف کنم؟

دستور `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` را اجرا کنید تا پس از بازگرداندن تنظیمات پروکسی سیستم، برنامه را با حفظ داده‌هایتان حذف کند. اگر چیزی نیاز به پاک‌سازی دستی داشت، [حذف برنامه](remove-the-app.fa.md) را ببینید.

## اگر کار نکرد

- **کلید Entire computer (کل رایانه) پنهان است.** بستهٔ `polkit` (یا `pkexec` در بعضی توزیع‌ها) را نصب کنید و برنامه را دوباره اجرا کنید.
- **یک VPN دیگر (WireGuard، Tailscale) فعال است.** `--device` حاضر نیست آن را بازنویسی کند؛ اول آن را قطع کنید یا از حالت فقط مرورگر استفاده کنید.
- **AppImage اجرا نمی‌شود.** دستور `chmod u+x 'FILE'` و پشتیبانی سیستم از FUSE را بررسی کنید، یا از ابزار ترمینال استفاده کنید.
- **سرورهای رایگان زیاد قطع می‌شوند.** برای سرورهای روزانه یا دستگاه‌های کاری، [سرور خودتان](own-server.fa.md) پایدارتر است.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
