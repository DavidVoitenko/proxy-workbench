---
layout: guide
lang: uz
title: "Skript, sun’iy intellekt agenti yoki n8n ni ulash"
description: "Mahalliy manzildan ishlaydigan proksi oling va qo‘shimcha ulash uchun mos usulni tanlang."
entrance: proxies
order: 23
---

# Skript, sun’iy intellekt agenti yoki n8n ni ulash

[English](api-mcp-n8n.md)

Bu sahifa skript yozadigan yoki avtomatlashtirish quradiganlar uchun. Skriptingiz o‘z kompyuteringizdagi ilovadan so‘rab, ishlaydigan proksi oladi. Tarmoqqa hech narsa ochilmaydi.

Avval [bepul proksi toping](find-free-proxies.uz.md) yoki [o‘z ro‘yxatingizni tekshiring](check-my-list.uz.md). Bepul proksilarni begonalar yuritadi, shuning uchun ular orqali parol yoki shaxsiy ma’lumotlarni yubormang.

**Kerakli tugma: Copy (Nusxalash)**

## Nima qilish kerak

Kompyuterdagi dastur hozircha o‘zbek tilida emas va inglizcha ko‘rsatiladi. Shu sababli tugma nomlari bu yerda inglizcha, ma’nosi esa qavs ichida berilgan.

1. Proxy Workbench’ni oching va chap tomondan **Gateway** (Shlyuz)ni tanlang.
2. **More settings** (Ko‘proq sozlamalar)ni oching. Sahifa pastida **API for your programs:** (Dasturlaringiz uchun API:) qatorini toping va **Copy** (Nusxalash)ni bosing.
3. Nusxalangan manzilni brauzerga qo‘ying. Bitta ishlaydigan proksini ko‘rasiz. Boshqasini olish uchun sahifani yangilang.
4. Xuddi shu manzildan skriptingizda foydalaning:

   ```sh
   curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'
   ```

<!-- screenshot: ../assets/screenshots/open/api-line.png | alt: The line API for your programs with the button Copy -->

## Ko‘proq kerak bo‘lsa

- **Dasturdan tekshiruv boshlash va natijalarni o‘qish.** Yuqoridan **Advanced mode** (Kengaytirilgan rejim)ni yoqing, **API Keys** (API kalitlar)ni oching va **Issue the first key** (Birinchi kalitni chiqarish)ni bosing. Maxfiy qator bir marta ko‘rsatiladi. Keyin [API qo‘llanmasi](../automation/api.md)ga amal qiling.
- **Sun’iy intellekt agenti.** Mahalliy MCP serveri nechta proksi ishlayotganini va tekshiruv qanday ketayotganini aytadi. Siz ko‘proq ruxsat bermaguningizcha u faqat o‘qiydi. [MCP qo‘llanmasi](../automation/mcp-status.md)
- **n8n.** O‘z n8n serveringizga `n8n-nodes-proxy-workbench` hamjamiyat tugunini o‘rnating. [n8n qo‘llanmasi](../automation/n8n.md)

## Ishlamasa

- **Brauzer proksi o‘rniga xato ko‘rsatadi.** Hozir SOCKS5 proksi bo‘lmasligi mumkin. Manzilda `socks5` ni `all` ga almashtiring yoki qayta qidiring.
- **Brauzer manzilni ocha olmayapti.** Proxy Workbench shu kompyuterda ishlab turishi kerak. Portni ilovadagi port bilan solishtiring.
- **API 403 javobini beradi.** Kalitda kerakli huquq yo‘q. Shu huquqqa ega boshqa kalit chiqaring.
- **Docker ishlatyapsiz.** Konteyner ichida `127.0.0.1` konteynerning o‘zini bildiradi. [Docker qo‘llanmasi](../automation/docker.md)ga qarang.
- **Chap tomondagi nomlar boshqacha.** **Advanced mode** (Kengaytirilgan rejim) yoqilgan. Ushbu sahifada tasvirlangan oddiy ko‘rinishga qaytish uchun yuqorida uni bosing.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
