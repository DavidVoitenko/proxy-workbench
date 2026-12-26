---
layout: guide
lang: uz
title: "Steam Deck: birinchi yangilanish va o‘yin rejimida VPN"
description: "Yangi Steam Deck’ni VPN tarmog‘i orqali yangilang va SteamOS’ni o‘zgartirmasdan WireGuard VPNni o‘yin rejimida faol saqlang."
entrance: open
order: 19.5
---

# Steam Deck: birinchi yangilanish va o‘yin rejimida VPN

[English](steam-deck.md)

Yangi Steam Deck cheklangan tarmoqda birinchi yangilanishini yuklay olmayapti yoki o‘yin rejimiga qaytganingizda VPN uzilib qolmoqda.

## Birinchi ishga tushirish va yangilanish

Birinchi sozlash ekranida proksi maydoni yo‘q, oddiy Android ulanish nuqtasi esa VPNni chetlab o‘tadi. Steam Deck’ni allaqachon VPN ishlab turgan tarmoqqa ulang:

- [O‘z serveringiz o‘rnatilgan marshrutizator](home-router.uz.md) yoki [Linux’dagi uy shlyuzi](home-gateway.uz.md).
- Proxy Workbench’da **Entire computer** (Butun kompyuter) yoqilgan va ulanish nuqtasi uchun internet ulashish sozlangan Windows kompyuter ([Xbox](xbox.uz.md)ga qarang).

[Valve qo‘llanmasi](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28)ga ko‘ra, LCD modellar batareyani saqlash rejimida yetkazib beriladi: Deck’ni yoqishdan oldin quvvat adapterini qisqa muddatga ulang.

## O‘yin rejimida VPN

Desktop Mode’da WireGuard profilini qo‘shish uni faqat o‘qish uchun mo‘ljallangan SteamOS tizim fayllarini o‘zgartirmasdan NetworkManager ichida saqlaydi ([Steam Deck Desktop savol-javobi](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)):

1. STEAM → Power → Switch to Desktop tugmalarini bosing (o‘ng trekpad sichqonchani harakatlantiradi; STEAM + X klaviaturani ochadi).
2. [O‘z serveringiz](i-have-a-key.uz.md) uchun WireGuard `.conf` faylini saqlang va Steam Deck’ka nusxalang.
3. System Settings → Connections (yoki Network) → + → Import VPN connection bo‘limini oching, `.conf` faylini tanlang va saqlang.
4. Yangi VPN ulanishida Connect tugmasini bosing va brauzerda biror sayt ochilishini tekshiring.
5. Ish stolida Return to Gaming Mode ustiga ikki marta bosing. Rejimni almashtirgandan keyin VPN hali ham faol ekanini tekshiring. U uyqu rejimi yoki qayta yoqishdan keyin saqlanib qoladi deb o‘ylamang. Uni o‘chirish uchun Desktop Mode’ga qayting va uzing.

O‘z serveringiz bo‘lmasa, Desktop Mode tarmoq sozlamalarida [Android’dagi VPNni ulashish](share-from-phone.uz.md) yoki kompyuterdan olingan **Manzil** va **Port** yordamida qo‘lda HTTP/HTTPS proksi o‘rnatishingiz mumkin. Faqat proksidan foydalanadigan ilovalar TCP trafigini u orqali yuboradi. UDP orqali onlayn o‘yinlar manzilingizni ochib qo‘yishi mumkin.

## Ishlamasa

- Uyqu rejimi yoki yangilanishdan keyin VPN yo‘qoldi. Desktop Mode’ga o‘ting va saqlangan WireGuard profilini qayta ulang. VPN vositalarini `pacman` orqali o‘rnatmang, chunki SteamOS yangilanishlari tizim darajasidagi o‘zgarishlarni o‘chirib tashlaydi.
- Ulashishni to‘xtatgandan keyin internet yo‘qoldi. Desktop Mode tarmoq sozlamalarida qo‘lda proksini o‘chiring.
- Birinchi yangilanish to‘xtab qoldi. VPN o‘rnatilgan marshrutizatorga simli Ethernet adapter orqali ulaning yoki yaqinroq serverni tanlang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
