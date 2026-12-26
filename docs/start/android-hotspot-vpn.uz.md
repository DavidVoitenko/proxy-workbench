---
layout: guide
lang: uz
title: "Android ulanish nuqtasi VPNni ulashmayapti"
description: "Nega oddiy Android ulanish nuqtasi VPNni chetlab o‘tadi va Workbench VPNni noutbuk, planshet, televizor yoki konsol bilan qanday ulashish mumkin."
entrance: open
order: 2.2
---

# Android ulanish nuqtasi VPNni ulashmayapti

[English](android-hotspot-vpn.md)

Oddiy Android ulanish nuqtasi trafigini to‘g‘ridan-to‘g‘ri mobil operatorga yuboradi va har qanday VPN ilovasini chetlab o‘tadi ([Android ulanish nuqtasi](https://support.google.com/android/answer/9059108), [VpnService](https://developer.android.com/reference/android/net/VpnService)). Shu sababli ulanish nuqtangizga ulangan qurilmalar odatiy manzilingizni ko‘radi. Ularni VPN orqali o‘tkazish uchun **Workbench VPN**da **VPNni ulashish**ni yoqing.

Ulanish nuqtasi yoqilganda **Workbench VPN** asosiy ekranda quyidagi yozuvni ko‘rsatadi: **“Internetni ulashyapsiz. Bu qurilmalar VPNdan tashqarida ishlaydi.”**

**Kerakli tugma: VPNni ulashish** (Androidda)

## Androidda VPNni qanday ulashish kerak

1. **Workbench VPN**ni server orqali ulang. Serversiz rejim VPNni ulasha olmaydi.
2. Telefonning ulanish nuqtasini yoqing yoki ikkala qurilmani bitta Wi-Fi tarmog‘iga ulang.
3. Asosiy sahifada **VPNni televizorga ulashish** (yoki **Yana → VPNni ulashish**) tugmasini, so‘ng **Ulashishni yoqish**ni bosing. QR kod, **Manzil** va **Port** paydo bo‘ladi (odatda port `8899`).
4. Boshqa qurilmani shu ulanish nuqtasi yoki Wi-Fi tarmog‘iga ulang va sozlang:
   - **Telefon yoki planshet:** kamerani QR kodga qarating. Ko‘rsatmalar va nusxalash tugmalari bor sozlash sahifasi ochiladi. iPhone va iPad’da **Settings → Wi-Fi → i → Configure Proxy → Automatic** bo‘limiga shu sahifadagi `/proxy.pac` manzilini kiriting. **Workbench VPN** o‘rnatilgan boshqa Android telefonda **Shu telefon orqali ulanish**ni bosing.
   - **Kompyuter, televizor yoki konsol:** tarmoq sozlamalarini oching, qo‘lda proksini tanlang va telefonda ko‘rsatilgan **Manzil** hamda **Port**ni kiriting. Login va parolni bo‘sh qoldiring.
5. Boshqa qurilma proksi orqali biror saytni ochganda, birinchi telefon bu sizning qurilmangiz ekanini so‘raydi. **Ha, ruxsat berish**ni bosing.

Sozlash sahifasini yoki `/proxy.pac` faylini ochish ruxsat so‘rovini chiqarmaydi. Har bir ruxsat berilgan qurilma faqat shu seans davomida tasdiqlangan bo‘lib qoladi.

## VPN orqali nimalar o‘tadi

- Proksi sozlamasi orqali (kompyuter, iPhone, iPad, televizor, konsol): brauzerlar, videolar va yuklamalar telefon orqali o‘tadi (faqat TCP). UDP orqali ishlaydigan aksariyat onlayn o‘yinlar va proksini e’tiborsiz qoldiradigan ilovalar uni chetlab o‘tadi.
- **Workbench VPN o‘rnatilgan boshqa Android telefonda:** barcha ilovalar birinchi telefon orqali o‘tadi, jumladan faol server UDPni qo‘llab-quvvatlasa, UDP orqali qo‘ng‘iroqlar va o‘yinlar ham.
- **Android TV yoki TV pristavka:** [Workbench VPNni to‘g‘ridan-to‘g‘ri televizorga](android-tv.uz.md) o‘rnatgan ma’qul.

Batafsil ma’lumot va muammolarni hal qilish: [Televizor, konsol yoki marshrutizator: Android telefondan](tv-console-router.uz.md#from-an-android-phone).

## Tugatganingizda

1. Bitta qurilma yonidagi **Uzish**ni yoki barchasini to‘xtatish uchun Androidda **Ulashishni o‘chirish**ni bosing. VPN yoki Wi-Fi uzilsa, ulashish ham avtomatik to‘xtaydi.
2. Boshqa qurilmada qo‘lda yoki avtomatik proksini yana **Off** (O‘chiq) holatiga qaytaring, aks holda unda internet ishlamaydi.

Begonalarning bepul serverlari orqali bankka kirmang va parol kiritmang ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)).

Ikkinchi telefon, USB kabel orqali kompyuter, telefondan proksi sifatida foydalanish yoki iPhone bilan uchta usul haqida [Telefon VPNini boshqa telefon yoki kompyuter bilan ulashish](share-from-phone.uz.md) sahifasini o‘qing.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
