---
layout: guide
lang: uz
title: "Workbench VPN Androidda qaysi ruxsatlarni so‘raydi?"
description: "Android nega VPN ruxsati, kamera, bildirishnomalar va yangilanishlar haqida so‘rashini bilib oling."
entrance: open
order: 2.1
---

# Workbench VPN Androidda qaysi ruxsatlarni so‘raydi?

[English](android-permissions.md)

Telefoningiz ilova trafikni kuzatishi mumkinligini aytadi va siz bunga ruxsat berish yoki bermaslikni hal qilishingiz kerak.

1. Bu so‘rov [Workbench VPN](phone-android.uz.md)da **Ulanish** tugmasini bosganingizdan keyin chiqqanini tekshiring. Ulanishni o‘zingiz boshlamagan bo‘lsangiz, bekor qiling.
2. Ulanishda kimga ishonishingizni hal qiling. VPN ruxsati ilovaga trafikni yo‘naltirish imkonini beradi. Server egasi qaysi saytlarga kirishingizni ko‘rishi mumkin. [Kim nimani ko‘radi](is-it-safe.uz.md)
3. Boshqa so‘rovlarni quyidagi ro‘yxat bilan solishtiring. Ruxsatlarni [Android ko‘rsatmalari](https://support.google.com/android/answer/9431959) bo‘yicha telefon sozlamalarida ko‘rib chiqing.

## Ruxsatlar nima uchun kerak

| Ruxsat | Maqsad |
| --- | --- |
| Internet va tarmoq holati | Serverlarga ulanish va tarmoq o‘zgarishlarini aniqlash. |
| Fon xizmati va uning VPN uchun maxsus turi | Ilovadan chiqqaningizda ulanishni saqlab turish. |
| Bildirishnomalar | Ulanish holati va VPN boshqaruv tugmalarini ko‘rsatish. |
| Qayta yuklashdan keyin ishga tushirish | Avvalgi VPN holatini tekshirib, qayta ulanish yoki VPN o‘chiqligini bildirish. |
| Kamera | O‘zingiz so‘raganda QR kodni skanerlash. O‘rniga havolani ham joylashtirishingiz mumkin. |
| Biometrika | Ilova qulfini yoqqan bo‘lsangiz, tizim orqali shaxsingizni tasdiqlash. |
| Paketlarni o‘rnatish va so‘rovsiz yangilash | Androidga Workbench VPN’ning tekshirilgan yangilanishini berish. Ruxsat berilsa, Android uni avtomatik o‘rnatishi mumkin. |

Ilovalarni tanlashingiz uchun VPN Androiddan qaysi ilovalar o‘rnatilganini so‘raydi. Ularning nomi telefoningizda qoladi. [AndroidManifest.xml](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/AndroidManifest.xml) ruxsatlar ro‘yxatida mikrofon, kontaktlar, xabarlar, joylashuv yoki barcha fayllarga kirish yo‘q. Siz tanlagan faylni ochish faqat o‘sha faylga kirish beradi. Ilova nimalarni saqlashi va qayerga murojaat qilishi haqida [Maxfiylik](../privacy.md) bo‘limini o‘qing.

## Agar so‘rov notanish ko‘rinsa

Bekor qiling va [ilova qayerdan olinganini tekshiring](phone-android.uz.md). Suhbatda kimdir so‘ragani uchun qo‘shimcha ruxsat bermang. Yordam olish uchun kodlar va shaxsiy ma’lumotlarsiz faqat so‘rov matnini yuboring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
