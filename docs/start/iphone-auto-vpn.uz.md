---
layout: guide
lang: uz
title: "iPhone’da VPN’ni avtomatik yoqish: notanish Wi-Fi va tanlangan ilovalar"
description: "Shortcuts, Connect On Demand va konfiguratsiya profili generatorimiz yordamida iPhone’da VPN’ni avtomatik yoqish usullari."
entrance: open
order: 14.1
---

# iPhone’da VPN’ni avtomatik yoqish: notanish Wi-Fi va tanlangan ilovalar

[English](iphone-auto-vpn.md)

Kompyutersiz ham iPhone tanlangan ilovani ochganingizda yoki uy Wi-Fi tarmog‘idan chiqqaningizda Apple’ning **Shortcuts** ilovasi ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) va [Karing](https://apps.apple.com/app/id6472431552) yordamida VPN’ni o‘zi yoqishi mumkin. VPN’ni doim yoqiq saqlash uchun iOS’ning **Connect On Demand** funksiyasidan foydalaning ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).

## Tanlangan ilova bilan

Hiddify’da tunnelni ilova tashqarisidan ishga tushirish uchun Shortcuts amali yo‘q, shuning uchun **Karing** dan foydalaning. iOS VPN konfiguratsiyasini saqlashi uchun avval Karing ichida bir marta qo‘lda ulaning.

1. **Shortcuts** ilovasini oching va **Automation** bo‘limiga o‘ting.
2. **+** tugmasini bosing va **App** ni tanlang.
3. Kerakli ilovani tanlang, **Is Opened** ni qoldiring, **Run Immediately** ni tanlang va **Next** tugmasini bosing.
4. **New Blank Automation** tugmasini bosing, **Karing** ni qidiring, uning VPN kalit amalini qo‘shing va **ON** ni yoqilgan holatga o‘tkazing.
5. **Done** tugmasini bosing. Ilovani yopganingizda VPN’ni o‘chirish uchun **Is Closed** va kaliti o‘chiq holatdagi ikkinchi avtomatlashtirish yarating.

Ba’zi iOS versiyalarida Karing’ning Shortcuts kaliti holatni yangilay olmasligi mumkin: shunday bo‘lsa, Karing ichidagi qalqonni bevosita bosing.

## Notanish Wi-Fi tarmog‘ida

Shortcuts har qanday noma’lum Wi-Fi o‘rniga nomlangan tarmoqlarda ishlaydi, shuning uchun uy tarmog‘ingizni tanlang:

1. **Shortcuts** ilovasida **Automation → + → Wi-Fi** ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) bo‘limini oching.
2. Uy tarmog‘ingizni tanlang, undan uzilishni belgilang, **Run Immediately** ni tanlang va VPN’ni yoqish uchun **Karing** amalini qo‘shing.
3. Uy tarmog‘ingizga ulanganingizda **Karing** ni o‘chiradigan ikkinchi avtomatlashtirish yarating.

VPN’ni doim ulangan holda saqlash uchun **Settings → VPN** bo‘limini oching, **Karing** yonidagi “i” belgisini bosing va **Connect On Demand** ni (yoki Karing ichida **Always keep connected** ni) yoqing.

Agar VPN o‘zi yoqilaversa va buni to‘xtatmoqchi bo‘lsangiz, [Istalgan VPN’ni qanday o‘chirish yoki olib tashlash](turn-off-vpn.uz.md) qo‘llanmasini ko‘ring.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
