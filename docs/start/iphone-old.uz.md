---
layout: guide
lang: uz
title: "Eski iPhone: iOS versiyangizga qaysi bepul ilova o‘rnatiladi"
description: "iOS versiyalari bo‘yicha bepul App Store ilovalari jadvali va iOS 12, 13 yoki 14 o‘rnatilgan iPhone’da nima qilish kerak."
entrance: open
order: 14.2
---

# Eski iPhone: iOS versiyangizga qaysi bepul ilova o‘rnatiladi

[English](iphone-old.md)

iOS versiyangizni **Settings → General → About** ([Apple](https://support.apple.com/109065)) bo‘limida tekshiring. iOS 15 va undan yangi versiyalarda beshta asosiy bepul App Store ilovasining barchasi to‘g‘ridan-to‘g‘ri o‘rnatiladi. iOS 12–14 da [Fair VPN](https://apps.apple.com/app/id1533873488), [OneClick](https://apps.apple.com/app/id1545555197) ilovalaridan foydalaning yoki iPhone’ga ilova o‘rnatmasdan uy Wi-Fi tarmog‘idagi kompyuter orqali ulaning.

| iOS versiyasi | Bepul ilova (ishlab chiquvchi) | Bilish foydali |
| --- | --- | --- |
| iOS 15.5 yoki undan yangi | [Hiddify Proxy & VPN](https://apps.apple.com/app/id6596777532) (Holistic Resilience) va barcha iOS 15.0 ilovalari | [Serverlar sahifasida](https://proxyworkbench.com/servers.uz.html) bir bosishlik **Hiddify** tugmasi bor |
| iOS 15.0 yoki undan yangi | [Karing](https://apps.apple.com/app/id6472431552) (SUPERNOVA NEBULA LLC), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215) (Flyfrog LLC), [Streisand](https://apps.apple.com/app/id6450534064) (ARCADIA ODYSSEY INC.), [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) (techlaim) | [Serverlar sahifasidan](https://proxyworkbench.com/servers.uz.html) obuna havolasini joylashtiring; [beshta ilova jadvaliga](iphone-apps.uz.md) qarang |
| iOS 14.0–14.8 | [OneClick](https://apps.apple.com/app/id1545555197) (WE MUM PTY LTD), [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | OneClick Shadowsocks, Trojan va VMess’ni qo‘llab-quvvatlaydi; [shifrlangan DNS profilimiz](iphone-dns-proxy.uz.md) ham ishlaydi ([Apple](https://support.apple.com/102400)) |
| iOS 13.0–13.7 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.), [1.1.1.1](https://apps.apple.com/app/id1423538627) (Cloudflare Inc.) | 1.1.1.1 shifrlangan DNS va WARP taklif qiladi, ammo qattiq tarmoqlarda bloklanishi mumkin |
| iOS 12.0–12.5 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | VLESS, VMess, Trojan va Shadowsocks’ni qo‘llab-quvvatlaydi |

Minimal iOS versiyalari va ilovalarning bepul ekanligi App Store orqali tekshirilgan (`itunes.apple.com/lookup`).

## iOS 12–14 da nima qilish kerak

1. [Fair VPN](https://apps.apple.com/app/id1533873488) (iOS 12+) yoki [OneClick](https://apps.apple.com/app/id1545555197) (iOS 14+) ilovasini o‘rnating. Ilovalarning mavjudligi Apple hisobingiz mamlakatiga bog‘liq.
2. [Serverlar sahifasini](https://proxyworkbench.com/servers.uz.html) oching va o‘zingiznikidan boshqa istalgan mamlakat havolasidan nusxa oling yoki o‘z server kalitingizni joylashtiring. Eski ilovalar yangi protokollarni (masalan, REALITY yoki Hysteria2) o‘tkazib yuborishi mumkin, shuning uchun oddiy VLESS, VMess, Trojan, Shadowsocks yozuvlari yoki o‘z serveringizni tanlaganingiz ma’qul.
3. Agar iPhone’ga hech bir ilova o‘rnatilmasa, kompyuterdan **Without apps, over this Wi-Fi** (Ilovalarsiz, shu Wi-Fi orqali) usulidan ([qo‘llanma](phone-iphone.uz.md#2-ilovalarsiz-shu-wi-fi-orqali)) yoki Linux [uy shlyuzidan](home-gateway.uz.md) foydalaning. Ikkalasi ham Wi-Fi bor istalgan iOS versiyasida ishlaydi.

Bu ilovalarni boshqa odamlar yaratadi va bu loyiha ularni nazorat qilmaydi. Pulli soxta nusxani o‘rnatmaslik uchun App Store’da ishlab chiquvchi nomini tekshiring.

Bepul serverlarni begona odamlar yuritadi va qaysi saytlarni ochganingizni ko‘radi. Ular orqali parol kiritmang va bankingizni ochmang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
