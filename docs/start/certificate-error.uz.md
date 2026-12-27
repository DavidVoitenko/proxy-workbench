---
layout: guide
lang: uz
title: "Sertifikat xatosi: soxtalashtirishmi yoki oddiy tarmoqmi?"
description: "Brauzer sertifikat haqida ogohlantirganda nimani tekshirish kerak: aldashni soat, Wi-Fi yoki ish tarmog‘i muammosidan ajratish."
entrance: both
order: 2.5
---

# Sertifikat xatosi: soxtalashtirishmi yoki oddiy tarmoqmi?

[English](certificate-error.md)

Brauzeringiz sayt sertifikati haqida ogohlantiradi yoki ulanish xavfsiz emas deydi, siz esa davom etish xavfsiz yoki yo‘qligini bilishingiz kerak.

1. To‘xtang va ogohlantirishni bosib o‘tmang. Sertifikat ogohlantirishi bor sahifada hech qachon parol, karta ma’lumotlari yoki kodlarni kiritmang.
2. Qurilmangiz sana va vaqtini tekshiring. Noto‘g‘ri soat yoki vaqt mintaqasi haqiqiy sertifikatlarni muddati o‘tgan yoki hali kuchga kirmagan qilib ko‘rsatadi ([Chrome yordami](https://support.google.com/chrome/answer/6098869), [Firefox yordami](https://support.mozilla.org/kb/troubleshoot-security-error-codes-secure-websites)). Avtomatik vaqtni yoqing va sahifani yangilang.
3. Ommaviy Wi-Fi va begonalarning serverlarini tekshiring. Mehmonxona yoki kafeda avval tarmoqqa kirish sahifasini yakunlang. Agar bepul server yoki proksi yoqilgan bo‘lsa, uziling yoki serverni almashtiring. [Sertifikat tekshiruvlari](../vpn/certificate-errors.md) va ilova ommaviy serverlar bilan qanday ishlashi haqida o‘qing ([Begonalarning serverlaridan himoya](../vpn/strangers-servers.md)).
4. Ish tarmog‘i yoki antivirusning HTTPS skanerini tekshiring. Sertifikat beruvchisini ko‘rish uchun ogohlantirish tafsilotlarini oching va IT administratoringizdan so‘rang. Proxy Workbench’da o‘z ichki HTTPS xizmatingizni sinash uchun faqat shu bitta sayt uchun administratorning SHA-256 bilan tekshirilgan ildiz sertifikatini tasdiqlang ([Bitta xizmat uchun korporativ CA](../gateway/personal-ca.md), [Korporativ CA](../gateway/corporate-ca.md)).
5. Wi-Fi orqali oflayn uzatishda bitta mahalliy ogohlantirish kutiladi. Ilovani [Internetsiz boshqa odamga uzatish](without-internet.uz.md) bilan olayotganda brauzer ogohlantiradi, chunki sahifa boshqa odamning qurilmasidan uzatiladi. Faqat o‘zingiz ishongan odam ko‘rsatgan QR koddan foydalaning. Raqamni kiritishdan oldin ularning ekranidagi manzilni tekshiring.
6. Faqat bitta sayt barcha tarmoqlarda ochilmayotganini tekshiring. Agar boshqa HTTPS saytlari oddiy ochilsa, sayt egasining sertifikati muddati o‘tgan yoki noto‘g‘ri sozlangan bo‘lishi mumkin.

## Ishlamasa yoki allaqachon davom etgan bo‘lsangiz

Begonalarning serverlaridan uziling va oddiy ulanishingizga yoki [o‘z serveringiz](own-server.uz.md)ga o‘ting. Agar ogohlantirishdan keyin parol yoki karta raqamini kiritgan bo‘lsangiz, [Bu qanchalik xavfsiz?](is-it-safe.uz.md) sahifasidagi tiklash bosqichlariga amal qiling.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
