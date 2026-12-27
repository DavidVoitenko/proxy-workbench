---
layout: guide
lang: fa
title: "فرستادن همهٔ Linux از راه یک نشانی"
description: "کل سیستم Linux را با یک آزمایش و بررسی از راه یک نشانی پروکسی یا سرور هدایت کنید."
entrance: expert
order: 36
---

# فرستادن همهٔ Linux از راه یک نشانی

[English](linux-whole-system.md)

تنظیمات پروکسی مرورگر باعث می‌شود ابزارهای ترمینال، سرویس‌های پس‌زمینه و بسیاری از برنامه‌های Linux مستقیم وصل شوند. می‌توانید با یک فرمان آماده و یک بررسی، کل دستگاه Linux را از راه یک نشانی عبور دهید.

برنامهٔ رایانه هنوز به زبان فارسی در دسترس نیست و انگلیسی را نشان می‌دهد. بنابراین نام دکمه‌های آن اینجا به انگلیسی و معنایشان داخل پرانتز آمده است.

محافظت کامل (`--device --kill-switch`) با دسترسی root اجرا می‌شود و به هستهٔ Linux 5.12 یا جدیدتر نیاز دارد (به همراه `systemd` برای اجرای خودکار). هر کاربر کلیدهای جداگانه‌ای نگه می‌دارد، پس `sudo` را در همهٔ مراحل نگه دارید.

1. مؤلفهٔ Mihomo را برای root نصب کنید: `sudo proxy-workbench unblock install`.
2. نشانی خود را ذخیره کنید (یک پروکسی مانند `socks5://user:pass@host:port`، `http://...` یا پیوند سرور مانند `vless://...`، `wireguard://...`): فرمان `sudo proxy-workbench unblock add` را اجرا کنید، خط را جای‌گذاری کنید و Ctrl+D را بزنید. برای یک پروکسی سادهٔ `host:port` بدون پیشوند، `--kind socks5` یا `--kind http` اضافه کنید.
3. ابتدا با یک آزمایش پنج‌دقیقه‌ای شروع کنید تا اگر دسترسی را از دست دادید همه‌چیز خودش برگردد:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   در اتصال SSH، برنامه پورت SSH را پیدا می‌کند و در دسترس نگه می‌دارد. اگر نتوانست پورت را تشخیص دهد، `--open-port 22` را اضافه کنید. پس از بررسی، `--try-minutes 5` را بردارید (یا برای سرورهای عمومی `--own` را با `--auto --agree` عوض کنید).
4. در یک ترمینال دوم، وضعیت و نشانی خروجی قابل مشاهده را بررسی کنید:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. با `Ctrl+C` یا `sudo proxy-workbench unblock down` قطع کنید. برای اجرای خودکار همراه با Linux:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

در یک دسکتاپ Linux دارای پنجره، به‌جای این کار مسیر **Internet → All ways and settings → Entire computer** (اینترنت → همهٔ روش‌ها و تنظیمات → کل رایانه) را روشن کنید (به `polkit`/`pkexec` نیاز دارد؛ [انتخاب کنید چه چیزهایی از VPN بگذرند](whole-computer.fa.md) را ببینید).

## اگر کار نکرد

- **یک VPN دیگر (WireGuard، Tailscale) فعال است.** گزینهٔ `--device` کار را رد می‌کند تا آن تونل سالم بماند؛ ابتدا آن را خاموش کنید یا با SSH مستقیم وارد شوید.
- **Root می‌گوید کلیدی وجود ندارد.** اجرای `add` بدون `sudo` کلیدها را برای کاربر معمولی شما ذخیره کرده است؛ `sudo proxy-workbench unblock add` را اجرا کنید.
- **یک پورت ورودی سرویس باید باز بماند.** `--open-port PORT` را اضافه کنید (TCP روی خود میزبان؛ کانتینرهای Docker با کلید قطع مسدود می‌مانند).
- **جزئیات بیشتر.** [یک سرور Linux بدون صفحه نمایش](../vpn/linux-server.md) را ببینید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
