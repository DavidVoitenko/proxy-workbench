---
layout: guide
lang: fa
title: "iPhone شما: یک راه مناسب"
description: "حداکثر به سه پرسش کوتاه پاسخ دهید و یک راه روشن برای باز کردن سایت‌های مسدودشده در iPhone یا iPad با تمام مراحل بگیرید."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# iPhone شما: یک راه مناسب

[English](iphone.md)

در App Store برنامه‌ای از خودمان نداریم. نمایهٔ ما را به برنامهٔ رایگان sing-box اضافه کنید یا از VPN داخلی استفاده کنید. مسئولیت سرورهای دیگران با ما نیست.

[sing-box · پروفایل با تنظیمات بیشتر](iphone-auto-switch.fa.md) · [بدون برنامه و App Store](iphone-built-in-vpn.fa.md) · [افزودن Proxy Workbench به صفحهٔ اصلی](iphone-home-screen.fa.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>دربارهٔ سرورهای رایگان:</strong> غریبه‌ها آن‌ها را اداره می‌کنند و می‌بینند چه سایت‌هایی را باز می‌کنید. از راه سرورهای رایگان بانکتان را باز نکنید و گذرواژه وارد نکنید.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="پرسش {done} از {total}" data-done-label="راه شما آماده است" data-next-tpl="امتحان کنید: {way}" data-announce-tpl="راه پیشنهادی: {way}" data-reset-announce="پاسخ‌ها پاک شدند. از نخستین پرسش شروع کنید." markdown="1">
<section class="iphone-picker plate" aria-label="انتخاب یک راه برای iPhone شما" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">پرسش ۱ از ۲</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>شروع دوباره</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>آیا رایانه‌ای کنارتان هست؟</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">بله</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">نه</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>آیا کلید یا سرور خودتان را دارید؟</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">بله</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">نه</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">نمی‌دانم چیست</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>چه چیزی را می‌خواهید باز کنید؟</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">سایت‌ها در مرورگر</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">همهٔ برنامه‌ها</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">برای دیدن مرحلهٔ بعد، روی یکی از پاسخ‌های بالا بزنید.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="Hiddify با فهرست ما" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>بهترین گزینه برای شما</span></p>

## Hiddify با فهرست ما در یک لمس

این راه برای همهٔ برنامه‌ها در iPhone یا iPad کار می‌کند و به رایانه نیاز ندارد. یک برنامهٔ رایگان از App Store نصب می‌کنید و فهرست باز سرورهای ما را (که هر ۳ ساعت بررسی می‌شود) اضافه می‌کنید.

1. برنامهٔ **Hiddify Proxy & VPN** را از [App Store](https://apps.apple.com/app/id6596777532) نصب کنید؛ سازنده Holistic Resilience است. رایگان است و به iOS یا iPadOS 15.5 یا جدیدتر نیاز دارد.
2. Hiddify را باز کنید. در نخستین اجرا، زیر **منطقه** (Region) کشوری را که الان در آن هستید، یا اگر نیست **سایر** (Other) را انتخاب کنید و روی **شروع** (Start) بزنید.
3. در iPhone، روی دکمهٔ یک‌لمسی زیر بزنید تا فهرست کامل سرورهای ما اضافه شود (یا [صفحهٔ سرورها](https://proxyworkbench.com/servers.fa.html) را باز کنید و در ردیف هر کشوری به‌جز کشور خودتان روی **Hiddify** بزنید). اجازه دهید Hiddify باز شود.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">افزودن فهرست ما به Hiddify</a></p>

4. Hiddify می‌پرسد **Add profile?** (افزودن پروفایل؟). **OK** را بزنید و صبر کنید تا فهرست اضافه شود.
5. دکمهٔ بزرگ و گرد **Tap to connect** (برای اتصال ضربه بزنید) را بزنید. Hiddify خودش سریع‌ترین سرور را انتخاب می‌کند.
6. iPhone دربارهٔ پیکربندی VPN می‌پرسد: **Allow** را بزنید و رمز iPhone را وارد کنید. این کار فقط یک بار انجام می‌شود.
7. صبر کنید تا **Connected** (متصل شد) نمایش داده شود و سایت یا برنامهٔ موردنظرتان را باز کنید.

اگر سایتی هنوز باز نمی‌شود، شاید Hiddify سروری در کشور خودتان انتخاب کرده باشد: روی کارت سرور زیر دکمهٔ بزرگ بزنید و سروری در کشور دیگری انتخاب کنید.

اگر پیوند یک‌لمسی کاری نکرد، [صفحهٔ سرورها](https://proxyworkbench.com/servers.fa.html) را باز کنید، روی **کپی کردن پیوند** بزنید (یا انگشتتان را روی پیوند **آینه** کنار آن نگه دارید و کپی کنید)، سپس در Hiddify بالا سمت راست **+** و بعد **Clipboard** (کلیپ‌بورد) را بزنید. برای گرفتن فهرست تازه در آینده، دکمهٔ دو فلش را در کارت پروفایل بزنید. افراد دیگری Hiddify را می‌سازند و این پروژه روی آن کنترلی ندارد.

<div class="caution" role="note"><p>غریبه‌ها این سرورهای رایگان را اداره می‌کنند و می‌بینند چه سایت‌هایی را باز می‌کنید. از راه آن‌ها گذرواژه وارد نکنید و بانکتان را باز نکنید.</p></div>

جزئیات بیشتر: [VPN رایگان در iPhone بدون رایانه](iphone-without-computer.fa.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">کار نکرد؟</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">راه بعدی را امتحان کنید</button>
    <button type="button" class="station iphone-prev" hidden>راه قبلی</button>
    <a class="iphone-alt-link" href="it-does-not-work.fa.html" hidden>باز کردن راهنمای کمک</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>بهترین گزینه برای شما</span></p>

## Karing (برنامهٔ دوم وقتی Hiddify کار نمی‌کند)

اگر Hiddify در App Store شما نیست، وصل نمی‌شود یا اتوماسیون Shortcuts پایین صفحه را می‌خواهید، از **Karing** استفاده کنید. Karing رایگان است (سازنده Supernova Nebula LLC، نسخهٔ iOS یا iPadOS 15.0 یا جدیدتر).

1. [Karing](https://apps.apple.com/app/id6472431552) را از App Store نصب کنید.
2. [صفحهٔ سرورها](https://proxyworkbench.com/servers.fa.html) را در iPhone باز کنید و در ردیف کشور دلخواهتان روی **کپی کردن پیوند** بزنید (از کشور خودتان استفاده نکنید). اگر GitHub باز نمی‌شود، انگشتتان را روی پیوند **آینه** کنار آن نگه دارید و آن را کپی کنید.
3. Karing را باز کنید و **Accept & Continue** (پذیرفتن و ادامه) را بزنید. زبانتان را انتخاب کنید و بالا سمت راست **Next** (بعدی) را بزنید. زیر **Country Or Region** (کشور یا منطقه)، جایی را که الان هستید انتخاب کنید. بدون تغییر چیز دیگری **Next** و در صفحهٔ آخر **Done** (انجام شد) را بزنید. منوی افزودن فهرست خودش باز می‌شود.
4. **Import From Clipboard** (افزودن از کلیپ‌بورد) را بزنید و اگر iPhone پرسید اجازهٔ جای‌گذاری بدهید.
5. در صفحهٔ **Add Profile Link** (افزودن پیوند پروفایل)، نشانی از قبل پر شده است. اگر **Remark** (ملاحظات) خالی است، هر نامی در آن بنویسید. تیک بالا سمت راست را بزنید، صبر کنید تا **Added successfully** (با موفقیت اضافه شد) نمایش داده شود و **Ok** را بزنید.
6. فلش بالا سمت چپ را بزنید تا به صفحهٔ اصلی برگردید، سپس پایین صفحه دکمهٔ گرد با سپر قرمز را بزنید. وقتی iPhone دربارهٔ پیکربندی VPN پرسید، **Allow** را بزنید و رمزتان را وارد کنید.
7. وقتی سپر سبز شد، سایت یا برنامهٔ موردنظرتان را باز کنید.

برای خاموش کردن VPN، دوباره همان سپر را بزنید. Karing هر ۱۲ ساعت فهرست را خودش به‌روز می‌کند. برای تازه‌سازی دستی، **My Profiles** (پروفایل‌ها) را باز کنید و روی ابرِ دارای فلش بزنید. نام سازنده را در App Store بررسی کنید (Supernova Nebula LLC) تا برنامهٔ پولی مشابه را نصب نکنید.

<div class="caution" role="note"><p>غریبه‌ها این سرورهای رایگان را اداره می‌کنند و می‌بینند چه سایت‌هایی را باز می‌کنید. از راه آن‌ها گذرواژه وارد نکنید و بانکتان را باز نکنید.</p></div>

جزئیات بیشتر: [VPN رایگان در iPhone بدون رایانه](iphone-without-computer.fa.md#اگر-hiddify-در-app-store-شما-نیست).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">کار نکرد؟</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">راه بعدی را امتحان کنید</button>
    <button type="button" class="station iphone-prev" hidden>راه قبلی</button>
    <a class="iphone-alt-link" href="it-does-not-work.fa.html" hidden>باز کردن راهنمای کمک</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="کلید خودتان" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>بهترین گزینه برای شما</span></p>

## کلید یا سرور خودتان

اگر از قبل پیوند یک سرور (`vless://`، `vmess://`، `ss://`، `trojan://`، `hysteria2://`، `tuic://`، `anytls://`، `wireguard://`) یا اشتراک `https://` دارید، آن را مستقیم روی iPhone اضافه کنید. بدون رایانه کار می‌کند و بیرون از خانه هم فعال می‌ماند.

1. کل خط را از نخستین حرف تا آخرین حرف کپی کنید.
2. **Hiddify Proxy & VPN** را از [App Store](https://apps.apple.com/app/id6596777532) نصب کنید (سازنده Holistic Resilience). اگر در App Store شما نیست، [Karing](https://apps.apple.com/app/id6472431552) را نصب کنید (سازنده Supernova Nebula LLC).
3. در Hiddify، بالا سمت راست **+** و بعد **Clipboard** (کلیپ‌بورد) را بزنید (اگر پرسید اجازهٔ جای‌گذاری بدهید). در Karing، بخش **My Profiles** (پروفایل‌ها) یا منوی افزودن را باز کنید، **Import From Clipboard** (افزودن از کلیپ‌بورد) را بزنید، اگر **Remark** (ملاحظات) خالی بود نامی بنویسید و تیک بالا سمت راست را بزنید.
4. دکمهٔ بزرگ اتصال را بزنید (در Karing، سپر گرد). وقتی iPhone دربارهٔ پیکربندی VPN پرسید، **Allow** را بزنید و رمزتان را وارد کنید.
5. سایت یا برنامهٔ موردنظرتان را باز کنید.

**پروکسی پولی با نام کاربری و گذرواژه دارید، یا می‌خواهید رایانه کد QR را آماده کند؟** Proxy Workbench را روی رایانه باز کنید، **Internet** (اینترنت) را انتخاب کنید، **I have my own proxy** (پروکسی خودم را دارم) را بزنید، خط را جای‌گذاری کنید و **Check and connect** (بررسی و اتصال) را بزنید. سپس **All ways and settings** (همهٔ راه‌ها و تنظیمات)، **Connect a phone, a TV, a console or a router** (اتصال گوشی، تلویزیون، کنسول یا روتر)، **iPhone و Apple TV** و **With my server** (با سرور خودم) را بزنید. کد را با دوربین iPhone اسکن کنید و صفحه را دنبال کنید.

پیوندتان را خصوصی نگه دارید: هر کسی آن را داشته باشد می‌تواند از سرورتان استفاده کند. شرکت هاستینگ یا فروشندهٔ پروکسی می‌بیند ترافیک کجا می‌رود. راهنماها: [اتصال سرور خودتان](i-have-a-key.fa.md) · [اتصال از راه پروکسی خودم](own-proxy.fa.md) · [راه‌اندازی سرور خودتان](own-server.fa.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">کار نکرد؟</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">راه بعدی را امتحان کنید</button>
    <button type="button" class="station iphone-prev" hidden>راه قبلی</button>
    <a class="iphone-alt-link" href="it-does-not-work.fa.html" hidden>باز کردن راهنمای کمک</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="رایانه در همان Wi-Fi" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>بهترین گزینه برای شما</span></p>

## از راه رایانه در همان Wi-Fi (یک کد QR)

روی iPhone به هیچ برنامه‌ای نیاز ندارید. رایانه‌تان روشن می‌ماند و اتصال VPN خود را از راه Wi-Fi خانه با Safari و بیشتر برنامه‌ها به اشتراک می‌گذارد. هنوز Proxy Workbench را ندارید؟ [برای رایانه‌تان بارگیری کنید](https://proxyworkbench.com/download.fa.html).

1. در رایانه، Proxy Workbench را باز کنید، **Internet** (اینترنت) را انتخاب کنید، **Connect** (اتصال) را بزنید و منتظر **You are connected** (وصل شدید) بمانید.
2. **All ways and settings** (همهٔ راه‌ها و تنظیمات)، سپس **Connect a phone, a TV, a console or a router** (اتصال گوشی، تلویزیون، کنسول یا روتر)، **iPhone و Apple TV** و **Without apps, over this Wi-Fi** (بدون برنامه، از راه این Wi-Fi) را بزنید. یک کد QR می‌بینید.
3. دوربین iPhone را به‌سمت کد بگیرید و صفحه را باز کنید. در آن صفحه روی **Copy the address** (کپی نشانی) بزنید.
4. در iPhone، مسیر **Settings → Wi-Fi** را باز کنید و روی «i» کنار شبکه‌تان بزنید.
5. در پایین‌ترین بخش، **Configure Proxy** را باز کنید، **Automatic** را انتخاب کنید، نشانی را در **URL** جای‌گذاری کنید و **Save** را بزنید.
6. به صفحهٔ گوشی برگردید و **Check** (بررسی) را بزنید.

**خوب است بدانید:** تماس‌ها، بازی‌ها، ایمیل و بعضی پیام‌رسان‌ها از کنار رایانه عبور می‌کنند (Telegram دکمهٔ خودش را در همان صفحه دارد). تا ۸ دستگاه می‌توانند هم‌زمان وصل شوند. اگر رایانه خاموش شود یا حدود یک دقیقه و نیم اتصالش قطع شود، iPhone بی‌سروصدا به اینترنت مستقیم برمی‌گردد. **وقتی کارتان تمام شد، Configure Proxy را دوباره روی Off بگذارید** تا هنگام خاموش بودن رایانه، سایت‌ها متوقف نشوند.

<div class="caution" role="note"><p>اگر رایانه از سرورهای رایگان استفاده می‌کند، غریبه‌ها آن‌ها را اداره می‌کنند و می‌بینند چه سایت‌هایی را باز می‌کنید. از راه آن‌ها گذرواژه وارد نکنید و بانکتان را باز نکنید.</p></div>

جزئیات بیشتر: [اتصال iPhone: سه روش](phone-iphone.fa.md#2-بدون-برنامه-از-طریق-این-wi-fi).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">کار نکرد؟</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">راه بعدی را امتحان کنید</button>
    <button type="button" class="station iphone-prev" hidden>راه قبلی</button>
    <a class="iphone-alt-link" href="it-does-not-work.fa.html" hidden>باز کردن راهنمای کمک</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="درگاه خانگی" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>بهترین گزینه برای شما</span></p>

## درگاه خانگی (همهٔ برنامه‌ها، بدون برنامه روی iPhone)

این راه برای یک رایانهٔ Linux است که در خانه روشن می‌ماند و با کابل Ethernet به روتر وصل است (یک NAS، یک Raspberry Pi یا مینی‌رایانه با Docker؛ [نیازمندی‌ها](home-gateway.fa.md#آیا-برای-من-مناسب-است) را ببینید). Wi-Fi روی رایانهٔ Linux کار نمی‌کند و Docker روی Windows و Mac نمی‌تواند به کانتینر نشانی خودش را در شبکهٔ خانگی بدهد. چیزی روی iPhone نصب نمی‌شود و تا وقتی روی Wi-Fi خانه هستید، ترافیک IPv4 همهٔ برنامه‌ها از درگاه عبور می‌کند (IPv6 را در روترتان خاموش کنید تا ترافیک از کنارش نرود).

1. فایل [compose.gateway.yml](../../compose.gateway.yml) را در یک پوشه روی دستگاه Linux بارگیری کنید.
2. یک فایل `.env` کنار آن با مقدارهای خروجی `ip route` بسازید (مقدارها را داخل گیومهٔ تکی بگذارید):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   کلید یا اشتراک خودتان را دارید؟ آن را در `PW_VPN_KEY='...'` بگذارید و `PW_VPN_STRANGERS` را پاک کنید.
3. کانتینر را اجرا کنید: `docker compose -f compose.gateway.yml up -d`.
4. صبر کنید تا `docker compose -f compose.gateway.yml ps` عبارت `healthy` را نشان دهد.
5. عددهای دقیق برای iPhone را چاپ کنید:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   اگر روتر شما IPv6 می‌دهد، اول IPv6 را در تنظیمات روتر خاموش کنید، وگرنه بخشی از ترافیک از کنار VPN عبور می‌کند.

6. در iPhone، **Settings → Wi-Fi** را باز کنید و روی «i» کنار شبکهٔ خانه بزنید. **Configure IP** را باز کنید، **Manual** را انتخاب کنید، مقدارهای **IP Address**، **Subnet Mask** و **Router** را از خروجی بالا وارد کنید و **Save** را بزنید. سپس **Configure DNS** را باز کنید، **Manual** را انتخاب کنید، ورودی‌های قبلی DNS را پاک کنید، نشانی **DNS** از خروجی را اضافه کنید و **Save** را بزنید.

وقتی از خانه بیرون می‌روید یا اینترنت عادی را می‌خواهید، **Configure IP** و **Configure DNS** را به **Automatic** برگردانید. اگر هیچ سرور VPN پاسخ ندهد، ترافیک IPv4 به‌جای خروج مستقیم متوقف می‌شود (با خاموش بودن IPv6 در روتر، هیچ چیز مستقیم خارج نمی‌شود).

<div class="caution" role="note"><p>با <code>PW_VPN_STRANGERS='yes'</code>، غریبه‌ها سرورها را اداره می‌کنند و می‌بینند چه سایت‌هایی را باز می‌کنید (بانک‌ها، سرویس‌های پرداخت، حساب‌های فروشندگان و خدمات دولتی فهرست ما مستقیم می‌روند مگر اینکه پنهان کردن نشانی روشن باشد). از راه سرورهای رایگان گذرواژه وارد نکنید و بانکتان را باز نکنید.</p></div>

جزئیات بیشتر: [VPN برای کل خانه: کنسول، تلویزیون، iPhone](home-gateway.fa.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">کار نکرد؟</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">راه بعدی را امتحان کنید</button>
    <button type="button" class="station iphone-prev" hidden>راه قبلی</button>
    <a class="iphone-alt-link" href="it-does-not-work.fa.html" hidden>باز کردن راهنمای کمک</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## خودش روشن شود

می‌توانید کاری کنید که iPhone هنگام باز کردن یک برنامهٔ دلخواه، با کمک برنامهٔ **Shortcuts** شرکت Apple و **Karing**، VPN را شروع کند. اول دست‌کم یک بار دستی داخل Karing وصل شوید تا iOS پیکربندی VPN را ذخیره کند.

1. برنامهٔ **Shortcuts** را در iPhone باز کنید و پایین صفحه به تب **Automation** بروید.
2. **+** را بزنید تا اتوماسیون تازه‌ای بسازید و سپس **App** را انتخاب کنید.
3. برنامهٔ دلخواهتان را انتخاب کنید، **Is Opened** را تیک‌خورده نگه دارید، **Run Immediately** را برگزینید و **Next** را بزنید.
4. **New Blank Automation** را بزنید، **Karing** را جست‌وجو کنید، فرمان کلید VPN آن را اضافه کنید و کلید **ON** را روشن بگذارید.
5. **Done** را بزنید. حالا باز کردن آن برنامه از Karing می‌خواهد وصل شود. برای خاموش کردن VPN هنگام خروج از برنامه، اتوماسیون دومی با **Is Closed** و همان کلید در حالت خاموش بسازید.

**همیشه وصل بماند (Connect On Demand):** برنامهٔ Karing از قابلیت **Connect On Demand** سیستم iOS هم پشتیبانی می‌کند. **Settings → VPN** را باز کنید، روی «i» کنار **Karing** بزنید و **Connect On Demand** را روشن کنید (یا **Always keep connected** را داخل Karing بزنید).

**دربارهٔ Hiddify:** برنامهٔ Hiddify هیچ فرمانی برای iOS Shortcuts ندارد که VPN را هنگام باز شدن یک برنامه روشن کند، چون تونل iOS آن از داخل خود برنامه شروع می‌شود (در تنظیماتش فقط **Always-on VPN** برای اتصال دوباره پس از قطعی وجود دارد). اگر می‌خواهید VPN هنگام باز کردن یک برنامهٔ مشخص روشن شود، از **Karing** استفاده کنید. توجه کنید که در بعضی نسخه‌های iOS ممکن است کلید Shortcuts در Karing وضعیت را به‌روزرسانی نکند: در آن صورت سپر را داخل Karing روشن کنید.

</section>

راهنماهای بیشتر برای iPhone: [هر پنج برنامهٔ رایگان](iphone-apps.fa.md) · [iPhone قدیمی (iOS 12–14)](iphone-old.fa.md) · [شروع خودکار روی Wi-Fi یا بر اساس برنامه](iphone-auto-vpn.fa.md) · [دور زدن VPN برای یک برنامه](iphone-exclude-app.fa.md) · [خراب شدن بعد از به‌روزرسانی iOS](iphone-after-update.fa.md) · [DNS رمزگذاری‌شده و پروکسی Wi-Fi](iphone-dns-proxy.fa.md).

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
