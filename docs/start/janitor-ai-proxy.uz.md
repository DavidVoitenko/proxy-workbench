---
layout: guide
lang: uz
title: "Janitor AI uchun proksi: tarmoq proksisi emas, model manzili"
description: "Nega IP:port proksilari Janitor AI’ning Proxy bo‘limiga mos kelmaydi va uning o‘rniga nima kiritish kerak."
entrance: open
order: 6.5
---

# Janitor AI uchun proksi: tarmoq proksisi emas, model manzili

[English](janitor-ai-proxy.md)

Siz “Janitor AI uchun proksi” deb qidirib `IP:port` manzillarini topdingiz yoki Proxy Workbench’dagi `127.0.0.1` manzilini Janitor AI’ning **Proxy** bo‘limiga joylab xato oldingiz.

Janitor AI’da (**API Settings → Proxy**) **Proxy** so‘zi HTTP yoki SOCKS5 tarmoq proksisini emas, balki **OpenAI bilan mos AI model API manzilini** (masalan, OpenRouter kabi model xizmatining `https://` URL manzilini) anglatadi.

1. Tarmoq ulanishini model URL manzilidan ajratib oling. Agar Janitor AI saytining o‘zi tarmog‘ingizda ochilmasa, avval brauzeringizni Proxy Workbench’da [bitta tugma bilan](connect.uz.md) ulang. Janitor AI sozlamalariga `127.0.0.1` yoki tarmoq proksisini **joylamang**.
2. OpenAI bilan mos chat completions API’ga ega rasmiy AI model provayderini tanlang (masalan, [OpenRouter](https://openrouter.ai/) yoki o‘zingiz ishonadigan boshqa xizmat) va u yerdagi hisobingizda API kalit yarating. Bu kalitni sir saqlang.
3. Provayderning modellar ro‘yxatidan aniq **Model Name** (model ID) ni birorta belgini o‘zgartirmasdan nusxalang.
4. Janitor AI chatida menyu → **API Settings → Proxy** bo‘limini oching, sozlama qo‘shing va quyidagilarni to‘ldiring:
   - **Model Name**: 3-qadamdagi aniq model ID.
   - **Proxy URL** (API URL): provayderning chat completions manzili (OpenRouter uchun: `https://openrouter.ai/api/v1/chat/completions`, oxiriga ortiqcha hech narsa qo‘shmang).
   - **API Key**: 2-qadamdagi API kalitingiz.
5. **Save Settings** tugmasini bosing va **brauzer sahifasini yangilang** (`F5`). Yangilamasangiz, Janitor AI yangi sozlamalarni e’tiborsiz qoldirishi mumkin.

## Ishlamasa

- **`401` yoki `403` xatosi.** API kalitni ortiqcha bo‘sh joylarsiz qayta joylang va provayder hisobingizda u faol ekanini tekshiring.
- **`404` xatosi yoki model topilmadi.** URL manzil `/chat/completions` bilan tugaganiga (OpenRouter uchun) va model ID provayder sahifasidagiga aynan mos kelishiga ishonch hosil qiling.
- **`429` xatosi (so‘rovlar limiti).** Bepul model tariflarida qat’iy so‘rov cheklovlari bo‘ladi; biroz kuting yoki boshqa model ID tanlang.
- **Janitor AI saytining o‘zi ochilmayapti.** [ChatGPT va boshqa sun’iy intellekt xizmatlari](ai-services.uz.md) yoki [Sayt yoki messenjer ochilmayapti](site-does-not-open.uz.md) sahifasiga qarang. Pulli API kalitlarni ishonchsiz bepul proksilar orqali hech qachon yubormang ([Bu qanchalik xavfsiz?](is-it-safe.uz.md)).

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
