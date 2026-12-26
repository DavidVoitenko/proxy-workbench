---
layout: guide
lang: uz
title: "Kichik ofis, ketayotgan xodimlar va mijoz profillari"
description: "O‘n kishigacha kirish huquqini bering, xodim ketganda uni bekor qiling va agentlik mijozlari hisoblarini alohida saqlang."
entrance: expert
order: 34
---

# Kichik ofis, ketayotgan xodimlar va mijoz profillari

[English](small-team.md)

Siz kichik jamoa yoki agentlikni boshqarasiz va o‘n kishigacha taklif qilish, kimdir ketganda kirishni to‘xtatish hamda mijozlar hisoblarini alohida saqlash kerak.

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Avval ishonchli serverlarni tayyorlang. Litsenziya va ish joyi qoidalarini tekshiring ([Proxy Workbench’dan ishda foydalansam bo‘ladimi?](use-at-work.uz.md)). Ish ma’lumotlari uchun begonalarning bepul serverlarini emas, [o‘z serveringiz](own-server.uz.md)ni yoki jamoaga tegishli pullik proksilarni ishlating.
2. O‘n kishigacha cheklov va amal qilish muddati bilan taklif qiling. **Internet → All ways and settings → For experienced people → Share my internet** (Barcha usullar va sozlamalar → Tajribali foydalanuvchilar uchun → Internetimni ulashish) bo‘limida mehmonlar sonini (20 tagacha), har bir kishi uchun kunlik trafikni va kunlar sonini (1 dan 365 gacha) belgilang, ochiq portlarni ko‘rib chiqing va har bir kishiga alohida taklif yuboring ([Boshqalarga kirish huquqi berish](../vpn/access-for-others.md)). Mehmonlar ochgan saytlar sizning IP manzilingizni ko‘radi. Har bir qurilma uchun shaxsiy obunalar (32 tagacha faol ruxsat, 60 soniyadan 90 kungacha) uchun [Qurilmalarga ruxsat](../vpn/vpn-grants.md)dan foydalaning. Pullar yoki to‘plamlarga faqat o‘qish uchun API v1 kirishi uchun [Jamoa kirishi](../gateway/team-access.md)ga qarang.
3. Kimdir ketganda kirishni bekor qiling. **Share my internet** (Internetimni ulashish) bo‘limida boshqalar ishlashda davom etishi uchun o‘sha kishi qatoridagi **Turn off** (O‘chirish)ni bosing (Hysteria 2 mehmonlari qayta ulanishi kerak bo‘lishi mumkin). Qurilma obunalari uchun **Sources → Manage device access** (Manbalar → Qurilmalar kirishini boshqarish) bo‘limini oching va **Revoke access** (Kirishni bekor qilish)ni tanlang (yoki `vpn-grants revoke` buyrug‘ini ishga tushiring). API kalitlari uchun `team-access revoke --key-id <ID>` buyrug‘ini bajaring.
4. Umumiy doimiy kalitlarni almashtiring. Obunani bekor qilish kelgusi yuklamalarni to‘xtatadi, ammo eski qurilmada saqlangan doimiy server kalitini o‘chira olmaydi. O‘sha kalitni serveringizda almashtiring.
5. Agentlik mijozlari hisoblarini ajrating (mijoz ruxsati bilan). Har bir mijozning alohida proksisini **My proxies** (Mening proksilarim)da saqlang yoki **Rotating Gateway → Group ports** (Aylanuvchi shlyuz → Guruh portlari)da har bir mijoz uchun bitta mahalliy TCP port yarating ([Guruh portlari](../gateway/group-ports.md)).
6. Har bir mijoz portini o‘z brauzer profiliga bog‘lang. Portlarni brauzer kengaytmasi uchun eksport qiling ([Brauzer guruhlari](../gateway/browser-groups.md)) yoki **To an antidetect browser** (Antidetekt brauzerga) tugmasi bilan alohida profillarga yuboring ([Antidetekt brauzerlar](../gateway/antidetect.md)).

## Ishlamasa

Provayderingiz kiruvchi ulashishni bloklasa, [o‘z serveringiz](own-server.uz.md) haqida o‘ylab ko‘ring. Ilova qayta ishga tushgach guruh portlari o‘chiq bo‘ladi, shuning uchun kerak bo‘lganda ularni qayta yoqing. Sobiq jamoadosh hali ham ulanayotgan bo‘lsa, uning qurilmasiga alohida doimiy kalit nusxalanmaganini tekshiring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
