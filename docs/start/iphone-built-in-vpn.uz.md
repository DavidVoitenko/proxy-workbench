---
layout: guide
lang: uz
title: "iPhone’dagi o‘rnatilgan VPN: nimalarni qila oladi va nimalarni qila olmaydi"
description: "Nega iPhone sozlamalari o‘zingizning IKEv2 serveringizni qo‘llab-quvvatlaydi, lekin VLESS, WireGuard yoki ochiq serverlar ro‘yxatini emas."
entrance: open
order: 14.8
---

# iPhone’dagi o‘rnatilgan VPN: nimalarni qila oladi va nimalarni qila olmaydi

[English](iphone-built-in-vpn.md)

Siz App Store’dan hech qanday ilova o‘rnatmasdan, faqat Apple’ning o‘rnatilgan **Settings → VPN** bo‘limi yoki `.mobileconfig` profili orqali iPhone’da VPN ishlatmoqchisiz.

- **Nimalarni qila oladi:** qo‘lda yoki `.mobileconfig` profili orqali qo‘shilgan **o‘zingizning IKEv2 serveringizga** (masalan, strongSwan) zamonaviy shifrlash (masalan, AES-256-GCM va SHA2-256), login va parol (EAP), sertifikat yoki umumiy kalit, MOBIKE va On-Demand qoidalari bilan ulana oladi. iPhone shifrlangan DNS uchun `.mobileconfig` profilini ham qabul qiladi (`proxy-workbench unblock share --dns`), lekin DNS’ning o‘zi VPN emas.
- **Nimalarni qila olmaydi:** Apple’ning o‘rnatilgan mijozi `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` va `WireGuard` protokollarini qo‘llab-quvvatlamaydi. Ochiq serverlar ro‘yxatlari o‘rnatilgan VPN sozlamalari orqali ulana olmaydi. Proxy Workbench’ning o‘z serverini sozlash qismi IKEv2 o‘rniga Mihomo o‘rnatadi, shuning uchun ilova tayyor VPN `.mobileconfig` profilini yaratmaydi. IKEv2’da trafikni yashirish ham yo‘q va VPN protokollarini filtrlaydigan tarmoqlarda u oson bloklanadi.

1. Agar o‘zingizning IKEv2 serveringiz allaqachon bo‘lsa, **Settings → General → VPN & Device Management → VPN → Add VPN Configuration** bo‘limini oching, **IKEv2** ni tanlang, Server, Remote ID, Local ID hamda login yoki sertifikatingizni kiriting, keyin uni yoqing.
2. Agar IKEv2 serveringiz `.mobileconfig` faylini bersa, uni **Safari**’da oching (boshqa brauzerlar faylni faqat saqlaydi), **Allow** tugmasini bosing va 8 daqiqa ichida **Settings → Profile Downloaded → Install** bo‘limini oching ([Apple](https://support.apple.com/102400)).
3. Ochiq serverlar ro‘yxatimizdan yoki VLESS, Trojan, Shadowsocks yoxud WireGuard kalitidan iPhone’da kompyutersiz foydalanish uchun App Store’dan bitta bepul ilovani o‘rnating: [Sizning iPhone’ingiz: mos keladigan bitta usul](iphone.uz.md) va [iPhone uchun beshta bepul ilova](iphone-apps.uz.md) sahifalariga qarang.
4. Agar ilova o‘rnata olmasangiz va shu Wi-Fi’da kompyuteringiz bo‘lsa, bir qatorli Wi-Fi proksi yoki shifrlangan DNS profilidan foydalaning: [Shifrlangan DNS va Wi-Fi proksi](iphone-dns-proxy.uz.md) sahifasiga qarang.

## Ishlamasa

- **O‘rnatilgan IKEv2 ulanishda to‘xtab qoladi yoki uziladi.** Tarmoq IKEv2’ni (UDP 500/4500) bloklayotgan bo‘lishi yoki server yangi iOS versiyalari qo‘llab-quvvatlamaydigan eski shifrlardan foydalanayotgan bo‘lishi mumkin. [Hiddify yoki Karing](iphone.uz.md) ilovasida trafikni yashiradigan protokolga o‘ting.
- **Yuklab olingan `.mobileconfig` yo‘qolib qoldi.** Uni 8 daqiqa ichida **Settings → Profile Downloaded** bo‘limida o‘rnating. Eski profillarni **Settings → General → VPN & Device Management** bo‘limida o‘chiring.
- **iPhone’ingizga qaysi variant mos kelishiga ishonchingiz komil emas.** [Sizning iPhone’ingiz: mos keladigan bitta usul](iphone.uz.md) sahifasidagi uchta qisqa savolga javob bering.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
