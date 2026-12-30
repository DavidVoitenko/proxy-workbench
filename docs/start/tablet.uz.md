---
layout: guide
lang: uz
title: "Planshet uchun VPN: Android va iPad"
description: "Android planshetga (Android 10 yoki yangisi) Workbench VPNni o‘rnating yoki iPad’da ochiq ro‘yxatimiz bilan bepul App Store ilovasidan foydalaning."
entrance: open
order: 3.5
---

# Planshet uchun VPN: Android va iPad

[English](tablet.md)

Ha, planshetlarda ishlaydi. Android planshet (Android 10 yoki yangisi) bepul **Workbench VPN** ilovamizni bevosita ishga tushiradi. iPad (iPadOS 15 yoki yangisi) ochiq serverlar ro‘yxatimiz bilan bepul App Store ilovasi, kompyuter yoki Android telefon orqali ulanadi.

**Kerakli tugma: Ulanish**

## Android planshetda

Sizga Android 10 yoki undan yangisi kerak, hisob shart emas.

1. Planshetda [yuklab olish sahifasini](https://proxyworkbench.com/download.uz.html#android) oching va Android faylini (`.apk`) bosing. Avval `ARM64` ni oling; planshet uni rad etsa, `ARMv7` (Chromebook yoki emulyatorda `x86-64`) dan foydalaning.
2. Yuklab olingan faylni oching. So‘ralganda brauzerga ilovalar o‘rnatishga ruxsat bering, keyin **Install** (O‘rnatish)ni bosing.
3. **Workbench VPN**ni oching, **Boshlash**, keyin **Ulanish**ni bosing.
4. Begonalarning bepul serverlarini ham qo‘shish uchun **Tushundim, ulanish**ni yoki ularni chetlab o‘tish uchun **Begonalar serverlarisiz**ni tanlang.
5. Android’ning VPN ruxsat so‘rovini tasdiqlang ([Google](https://support.google.com/android/answer/9089766)).
6. **Ulangan** yozuvini kuting, keyin Android sozlamalarida brauzer uchun noma’lum ilovalarni o‘rnatish ruxsatini o‘chiring.

Android’dagi o‘rnatish xatolari (jumladan Samsung **Auto Blocker**), USB orqali o‘rnatish va qo‘shimcha imkoniyatlar uchun [Android telefonda bloklangan saytlarni ochish](phone-android.uz.md#does-not-install)ga qarang.

## iPad’da

Bizning ilovamiz App Store’da yo‘q. Buning o‘rniga bepul uchinchi tomon ilovasini (ushbu loyihadan tashqarida yaratilgan) o‘rnating va har 3 soatda tekshiriladigan ochiq serverlar ro‘yxatimizni qo‘shing:

1. [App Store](https://apps.apple.com/app/id6596777532)dan **Hiddify Proxy & VPN** ilovasini o‘rnating (dasturchi Holistic Resilience, iPadOS 15.5 yoki yangisi). Hududingizda bo‘lmasa, [App Store](https://apps.apple.com/app/id6472431552)dan **Karing** ilovasini o‘rnating (dasturchi Supernova Nebula LLC, iPadOS 15.0 yoki yangisi).
2. iPad’da [serverlar sahifasini](https://proxyworkbench.com/servers.uz.html) oching va **Mamlakatlar** bo‘limigacha pastga tushing.
3. Hiddify’da o‘zingiznikidan boshqa istalgan mamlakat qatoridagi **Hiddify** tugmasini bosing, **Add profile?** → **OK** ni tasdiqlang va **Tap to connect**ni bosing. Karing’da **Nusxalash** tugmasini bosing va [iPhone va iPad qo‘llanmasi](iphone-without-computer.uz.md#app-storeingizda-hiddify-bolmasa)da ko‘rsatilganidek import qiling.
4. iPadOS so‘raganda VPN konfiguratsiyasiga ruxsat bering ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)) va **Connected** (Ulangan) yozuvini kuting.

iPad’ni [kompyuter orqali](phone-iphone.uz.md) yoki [Android telefondan](android-hotspot-vpn.uz.md) ham ulashingiz mumkin.

## Bilish kerak

- Bepul serverlar begonalarga tegishli va ularning egalari qaysi saytlarni ochganingizni ko‘radi. Ular saytlar va video uchun mos, parollar, bank yoki hujjatlar uchun emas. [Bu qanchalik xavfsiz?](is-it-safe.uz.md)ga qarang.
- O‘z serverlaringizni Android qurilmalari o‘rtasida ko‘chirish uchun **Yana → Boshqa telefonga ko‘chirish** bo‘limidan foydalaning (planshetlarda ham ishlaydi).
- Bepul serverlar kelib-ketadi. Har kuni barqaror ulanish uchun [o‘z serveringiz](i-have-a-key.uz.md) yoki [o‘z proksingiz](own-proxy.uz.md)ni qo‘shing.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
