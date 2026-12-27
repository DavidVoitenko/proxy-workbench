---
layout: guide
lang: uz
title: "VPN’dan keyin internetni tuzatish"
description: "Windows, macOS yoki Linux’da o‘chirilgan yoki olib tashlangan VPN nima qoldirganini toping, sozlamalarni rozilik bilan qaytaring va Windows VPN xato kodlarini tekshiring."
entrance: both
order: 6.5
---

# VPN’dan keyin internetni tuzatish

[English](fix-internet.md)

VPN’ni o‘chirdingiz yoki olib tashladingiz va saytlar ochilmay qoldi. Boshqa dastur ortidan proksi yoki DNS manzilini qoldirgan bo‘lishi mumkin. Avval VPN ilovasini o‘chirish yoki olib tashlash uchun [Istalgan VPN’ni qanday o‘chirish yoki olib tashlash](turn-off-vpn.uz.md) sahifasiga qarang.

**Kerakli karta: Fix internet after a VPN (VPN’dan keyin internetni tuzatish)**

Kompyuterdagi dastur hozircha o‘zbek tilida mavjud emas va inglizcha ko‘rsatiladi. Shuning uchun uning tugmalari nomi bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

## 1. O‘zgartirishsiz tekshirish

**Fix internet after a VPN** (VPN’dan keyin internetni tuzatish) kartasini oching va **Inspect** (Tekshirish) tugmasini bosing. Tekshiruv kompyuteringizda qoladi, hech narsani o‘zgartirmaydi va birorta saytni ochmaydi.

U quyidagilarni tekshiradi:
- Windows, macOS va Linux’da tizim proksisi va avtomatik proksi tanlash (PAC yoki WPAD).
- DNS manzillari, shu jumladan hech bir DNS xizmati eshitmayotgan paytda `127.0.0.1` ga yoki yaroqsiz manzilga yo‘naltirilganlari.
- VPN ilovalari qoldirgan standart marshrutlar va tarmoq adapterlari.
- Ma’lum VPN va proksi vositalarining fon xizmatlari.
- Proksi muhit o‘zgaruvchilari (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `FTP_PROXY`, `NO_PROXY`).
- Windows xizmat proksisi (WinHTTP) va Windows DNS qoidalari (NRPT).
- Proksini qayta yoqishi mumkin bo‘lgan avtoishga tushuvchi dasturlar va rejalashtirilgan vazifalar.

Qator yonida ko‘rsatilgan ilova nomlari shunchaki ishora. Haqiqiy sabab boshqa bo‘lishi mumkin.

## 2. Rozilik bilan tuzatish va bekor qilish

Tekshiruvdan keyin ilova bajara oladigan xavfsiz o‘zgarishlar ro‘yxatini ko‘rsatadi. Siz uchun hech narsa oldindan belgilanmagan.

1. Ro‘yxatni o‘qing va faqat o‘zingiz xohlagan qadamlarni belgilang.
2. **Apply selected** (Tanlanganlarni qo‘llash) tugmasini bosing. Har bir qadamdan oldin ilova avvalgi qiymatni `~/.proxy-workbench/repair/undo.json` faylida saqlaydi.
3. Sozlamalarni joyiga qaytarish uchun **Inspect** (Tekshirish)ni bosing, saqlangan qadamlarni belgilang va **Undo** (Bekor qilish)ni bosing.

Tekshiruvni qayta ishga tushirish saqlangan zaxiralarni hech qachon buzmaydi. Zaxira olinganidan keyin tashqi vosita biror sozlamani o‘zgartirsa, ilova sozlamaga ham, zaxiraga ham tegmaydi.

**Ish yoki boshqariladigan kompyuter.** Guruh siyosatlari, MDM profillari yoki NRPT qoidalari mavjud bo‘lsa, karta faqat tekshirish rejimiga o‘tadi. Administratoringizdan so‘rang.

**Proxy Workbench’ning o‘zi.** Ilovaning o‘z ulanishi, himoyasi yoki tiklanishi faol bo‘lsa, karta o‘z tiklash jarayoniga xalaqit bermaslik uchun faqat tekshiradi. Proxy Workbench sozlagan hamma narsani olib tashlash uchun [Ilovani o‘chirib tashlash](remove-the-app.uz.md) sahifasiga qarang.

## 3. Proksi o‘z-o‘zidan qayta yoqiladi

Ba’zi dasturlar tizimga kirishda yoki jadval bo‘yicha tizim proksisini qayta yoqadi. Tekshiruv quyidagilarni belgilaydi:
- **Windows:** nomlari yoki buyruqlarida VPN yoxud proksi yozuvchisi tilga olingan (`ProxyEnable`, `ProxyServer`, `AutoConfigURL`, `winhttp set proxy`, `Set-ItemProperty` yoki `reg add`) avtoishga tushish bandlari va yoqilgan rejalashtirilgan vazifalar.
- **macOS:** `~/Library/LaunchAgents` papkasidagi yoqilgan plist fayllar.
- **Linux:** `~/.config/autostart` papkasidagi yoqilgan `.desktop` fayllar.

Proksi yozadi deb belgilangan qatorlar buyruq proksi sozlamalarini o‘zgartirishga o‘xshashini anglatadi. Startup, Task Scheduler, Login Items yoki ish stoli avtoishga tushish sozlamalarini oching, o‘sha nomni toping va dastur ichida avtomatik proksi sozlashni o‘chiring.

## 4. WSL 2 va Docker

Ikkala sozlama alohida taklif qilinadi va faqat belgilaganingizda qo‘llanadi.

- **WSL 2 (Windows 11 build 22621 yoki undan yangisi):** `~/.wslconfig` faylidagi `[wsl2]` ostiga izohlar, qator oxirlari va boshqa bo‘limlarga tegmasdan `dnsTunneling=true` va `autoProxy=true` qo‘shadi. Qo‘llash yoki bekor qilishdan keyin ishingizni saqlang va WSL’ni qayta ishga tushiring.
- **Docker:** `http://host.docker.internal:<port>` ga yo‘naltiradigan `docker run --env-file` uchun `~/.proxy-workbench/repair/docker-proxy.list` faylini yaratadi. Ilova Docker hisob ma’lumotlarini hech qachon ochmaydi. Linux Engine’da `--add-host=host.docker.internal:host-gateway` qo‘shing. Agar `DOCKER_HOST`, `DOCKER_CONTEXT` yoki `DOCKER_CONFIG` o‘rnatilgan bo‘lsa, shu sozlamalarni bevosita Docker’da tekshiring.

## 5. Windows VPN xato kodlari

Tuzatish kartasidagi **Windows VPN error code** (Windows VPN xato kodi) maydoniga kodni kiriting yoki ushbu oflayn buyruqni bajaring:

```sh
proxy-workbench diagnose vpn-error 809
```

Qo‘llab-quvvatlanadigan kodlar:

- **628:** Server ulanishni yakunladi. **Sozlamalar → Tarmoq va internet → VPN**ni oching. Ulanishni tanlang, provayderingiz bilan manzil va VPN turini tekshirib, qayta urinib ko‘ring.
- **691:** Kirish rad etildi. VPN bo‘limida ulanish → **Advanced options** (Qo‘shimcha parametrlar) → **Clear sign-in info** (Kirish ma’lumotlarini tozalash)ni tanlang. Ma’lumotlaringizni qayta kiriting. Muammo qolsa, administratoringizdan ruxsatni tekshirishni so‘rang.
- **720:** Tarmoq protokolini kelishish amalga oshmadi. Win+R bosing, `ncpa.cpl` kiriting va VPN xossalari → **Networking** (Tarmoq)ni oching. Provayderingiz talab qiladigan IPv4 yoki IPv6 protokoli yoqilganini tekshiring.
- **789:** L2TP/IPsec xavfsizlik kelishuvi amalga oshmadi. VPN xossalari → **Security** (Xavfsizlik) → **Advanced settings** (Qo‘shimcha sozlamalar)ni oching. Autentifikatsiya usuli, sertifikat yoki umumiy kalitni administratoringiz bilan tekshiring.
- **806:** Server javob berdi, lekin tunnel ishlamadi. PPTP uchun administratordan GRE (47-protokol)ni tekshirishni so‘rang. Provayderingiz qo‘llab-quvvatlasa, VPN sozlamalarida boshqa turni tanlang.
- **809:** VPN serveri o‘z vaqtida javob bermadi. VPN → **Advanced options** → **Edit** (Tahrirlash)ni ochib, manzilni tekshiring. IPsec uchun administratordan UDP 500 va 4500 portlarini tekshirishni so‘rang.
- **868:** DNS server nomini aniqlay olmadi. VPN → **Advanced options** → **Edit** ni ochib, nomni tekshiring. To‘g‘ri bo‘lsa, tuzatish kartasida **Inspect** (Tekshirish)ni bosib, DNS’ni tekshiring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
