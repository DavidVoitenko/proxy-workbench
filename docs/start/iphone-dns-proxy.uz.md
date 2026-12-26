---
layout: guide
lang: uz
title: "Bitta faylda shifrlangan DNS va bir qatorli Wi-Fi proksi"
description: "Ilovasiz iPhone uchun Proxy Workbench’da hozir bor imkoniyatlar: shifrlangan DNS profili va bir qatorli avtomatik Wi-Fi proksi."
entrance: open
order: 14.6
---

# Bitta faylda shifrlangan DNS va bir qatorli Wi-Fi proksi

[English](iphone-dns-proxy.md)

Ikkala variant ham Proxy Workbench’da allaqachon bor va shu Wi-Fi’dagi kompyuter orqali ishlaydi: shifrlangan DNS profili terminaldan beriladi, bir qatorli Wi-Fi proksi esa to‘g‘ridan-to‘g‘ri kompyuter dasturining ichida joylashgan. Ularning hech biri uy Wi-Fi’idan tashqarida to‘liq VPN o‘rnini bosa olmaydi.

## Bitta faylda shifrlangan DNS (iOS 14 va undan yangi)

`.mobileconfig` profili DNS so‘rovlarini Cloudflare (`cloudflare`), Google (`google`), Quad9 (`quad9`) yoki AdGuard (`adguard`) orqali shifrlaydi. Bu VPN emas: u faqat DNS so‘rovlarini oddiy bloklashlardan yashiradi va IP-manzilingizni o‘zgartirmaydi ([Proksi, VPN, Tor yoki DNS](vpn-proxy-tor-dns.uz.md)).

1. Kompyuter terminalida quyidagi buyruqni bajaring:

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   `cloudflare` o‘rniga `google`, `quad9` yoki `adguard` yozishingiz mumkin.
2. Shu Wi-Fi’da iPhone kamerasi bilan QR-kodni skanerlang va sahifani **Safari** da oching (boshqa brauzerlar profilni o‘rnatmaydi). Kompyuteringiz sertifikati haqidagi ogohlantirish kutilgan holat: faqat manzil mos kelsa davom eting.
3. **Download the setting** (Sozlamani yuklab olish) va **Allow** tugmalarini bosing.
4. 8 daqiqa ichida **Settings → Profile Downloaded** bo‘limini oching va **Install** tugmasini bosing ([Apple](https://support.apple.com/102400)).

Keyinroq profilni olib tashlash uchun **Settings → General → VPN & Device Management** bo‘limini oching va **Remove Profile** tugmasini bosing ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)). Saytda kompyuter tugmasi yoki to‘g‘ridan-to‘g‘ri `.mobileconfig` yuklab olish hali yo‘q: hozircha u faqat terminaldan ishlaydi. Batafsil: [Kompyuterdan telefonlarni ulash](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone).

## Wi-Fi’da bir qatorli proksi

Bu usul iPhone’ga ilova o‘rnatmasdan Safari va ko‘pchilik iPhone ilovalarini kompyuteringizdagi Proxy Workbench ulanishi orqali o‘tkazadi ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)).

Kompyuterdagi dastur hozircha ingliz tilida ko‘rsatiladi, shuning uchun tugmalar nomi inglizcha, ma’nosi esa qavs ichida berilgan.

1. Kompyuterda **Internet**ni oching, **Connect** (Ulanish) tugmasini bosing va **You are connected** (Ulandingiz) yozuvini kuting.
2. **All ways and settings** (Barcha usullar va sozlamalar) → **Connect a phone, a TV, a console or a router** (Telefon, televizor, konsol yoki routerni ulash) → **iPhone** → **Without apps, over this Wi-Fi** (Ilovalarsiz, shu Wi-Fi orqali)ni bosing. (Terminalda: `proxy-workbench unblock share --wifi`.)
3. iPhone’da QR-kodni skanerlang va **Copy the address** (Manzilni nusxalash) tugmasini bosing.
4. **Settings → Wi-Fi** bo‘limini oching, tarmog‘ingiz yonidagi “i” belgisini bosing, pastdagi **Configure Proxy** ni oching, **Automatic** ni tanlang, manzilni **URL** maydoniga joylashtiring va **Save** tugmasini bosing.
5. Telefondagi sahifaga qayting va **Check** (Tekshirish) tugmasini bosing.

**Cheklovlar:** faqat kompyuter yoqiq va shu Wi-Fi’da bo‘lganda ishlaydi (yonida kompyutersiz masofaviy bir qatorli proksi yo‘q). Qo‘ng‘iroqlar, o‘yinlar, pochta va ayrim messenjerlar kompyuterni chetlab o‘tadi. Ishingiz tugagach, **Configure Proxy** ni yana **Off** holatiga qaytaring, aks holda kompyuter o‘chiq paytda saytlar ochilmay qoladi. Batafsil: [iPhone’ni ulash: uchta usul](phone-iphone.uz.md#2-ilovalarsiz-shu-wi-fi-orqali).

Kompyuteringiz bepul serverlardan foydalansa, ularni begona odamlar yuritadi va qaysi saytlarni ochganingizni ko‘radi. Ular orqali parol kiritmang va bankingizni ochmang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
