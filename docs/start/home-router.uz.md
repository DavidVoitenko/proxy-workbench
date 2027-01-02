---
layout: guide
lang: uz
title: "O‘z VPN serveringiz uchun router faylini tayyorlash"
description: "Oltita router oilasi uchun WireGuard profili yoki OpenClash uchun VLESS profili yarating. Faylni oflayn tekshiring va orqaga qaytish yo‘lini saqlang."
entrance: open
order: 34.1
---

# O‘z VPN serveringiz uchun router faylini tayyorlash

[English](home-router.md)

Sizga [o‘z serveringiz](own-server.uz.md) va router uchun alohida mijoz profili kerak bo‘ladi. Xuddi shu WireGuard mijozini bir vaqtda telefonda qayta ishlatmang. Bepul ochiq ro‘yxatlarni routerga qo‘ymang. Buyruq bitta mahalliy faylni qabul qiladi va server kimga tegishli ekanini tekshira olmaydi.

## Faylni tayyorlash

1. **Avval kompyuteringizga zaxira nusxasini saqlang.** Joriy DNS, marshrutlar, qurilma qoidalari va VPN sozlamalarini yozib oling. Tekshirayotgan paytda routerga kabel bilan ulangan bo‘ling. Yangi profil nomidan foydalaning.
2. Proxy Workbench o‘rnatilgan Linux yoki macOS’da shaxsiy profilingizni shaxsiy mahalliy papkaga `input.conf` nomi bilan saqlang. Cheklov 16 KiB. Oddiy fayldan foydalaning va kalitni buyruq satriga kiritmang.
3. Quyidagi birinchi ustundan nomni tanlang. Masalan, Keenetic uchun quyidagini bajaring:

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. Import qilishdan oldin `router-kit/steps.txt` faylini oching. Dastur profilni oflayn tekshiradi, import faylini `0600` ruxsatlari bilan yozadi va routerni o‘zgarishsiz qoldiradi. Har safar yangi papka tanlang. Papka va zaxira nusxasini maxfiy saqlang.

WireGuard uchun bitta interfeys, bitta peer, bitta IPv4 manzil va `AllowedIPs = 0.0.0.0/0` yozilgan standart mijoz fayli kerak. Agar IPv6 manzil qo‘shsangiz, u bilan birga `::/0` ni ham kiriting. Faqat IPv4 profili ham IPv6 trafigi tunnelni chetlab o‘tmasligi uchun `::/0` ni ko‘rsatishi mumkin. Skriptlar, qidiruv domenlari, AmneziaWG va bir-birining ustiga tushadigan marshrutlar rad etiladi. Dastur toza `home.conf` faylini yozadi va uni qaytadan tahlil qiladi. Import qilishdan oldin modelingiz IPv6, DNS va qo‘shimcha maydonlarni qo‘llab-quvvatlashini tekshiring.

VLESS faqat [OpenClash](https://github.com/vernesong/OpenClash) va mos Mihomo yadrosiga ega `openwrt` uchun. Kirish fayliga TLS sertifikat tekshiruvi yoki Reality’li bitta VLESS havolasini saqlang. Buyruq `home.yaml` faylini yaratadi. OpenClash’da **Config Manage → Upload** dan foydalaning. Yoqishdan oldin uning marshrutlash va DNS sozlamalarini tekshiring. Bu OpenWrt uchun alohida paket. Jadvaldagi boshqa hech bir maqsad bu buyruqda VLESS’ni qabul qilmaydi.

## WireGuard qayerga import qilinadi

Modelingiz uchun ishlab chiqaruvchi qo‘llanmasidan foydalaning. Agar ko‘rsatilgan mijoz yoki import opsiyasi bo‘lmasa, shu yerda to‘xtang.

| Nomi | Import va marshrutlash |
| --- | --- |
| `openwrt` | [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js) bilan [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client). Network → Interfaces bo‘limida `pwhome` nomli WireGuard VPN interfeysini qo‘shing. Load configuration’dan foydalaning. Firewall zonasi, yo‘naltirish va Route Allowed IPs’ni tekshiring. Standart marshrut butun uyga ta’sir qilishi mumkin. |
| `keenetic` | WireGuard bilan [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html). Other connections → WireGuard bo‘limida Import from a file’ni tanlang. [Tunnel orqali internetga kirish](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) va ulanish ustuvorliklarini tekshiring. |
| `mikrotik` | `wg-import config-file` bilan [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/). `home.conf` faylini Files bo‘limiga yuklang, keyin `steps.txt` dagi import buyrug‘ini bajaring. Importdan keyin yuklangan faylni o‘chiring. Interfeys manzili, marshrutlar, firewall va source NAT’ni tekshiring. Importning o‘zi televizorni VPN’ga yo‘naltirmaydi. |
| `asus-merlin` | WireGuard Client bilan [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog). VPN → VPN Client bo‘limida WireGuard’ni tanlang, faylni import qiling va VPN Director’da qurilma qoidasini belgilang. |
| `gl-inet` | [GL.iNet firmware 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). VPN → WireGuard Client bo‘limida qo‘lda profil qo‘shing va faylni yuklang. VPN Dashboard’da profil va qurilmalarni tanlang. |
| `fritzbox` | [WireGuard provayder importi bilan FRITZ!OS](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). Internet → Permit Access → VPN (WireGuard) bo‘limida tarmoq ulanishini qo‘shing. Masofaviy tomon uchun mavjud konfiguratsiyani tanlang va faylni import qiling. Qaysi qurilmalar undan foydalanishini tekshiring. |

## Tekshirish va bekor qilish

Yoqishdan oldin DNS, IPv6 va tunnel uzilganda trafikni bloklash opsiyasini tekshiring. Aks holda router trafikni to‘g‘ridan-to‘g‘ri yuborishi mumkin. Imkoni bo‘lsa bitta qurilmadan boshlang. [Uning manzilini tekshiring](check-connection.uz.md) va VPN serverini uzganingizda yangi sahifa ochilmay qolishini tasdiqlang.

Bekor qilish uchun yangi qurilma qoidasini olib tashlang, yangi profilni to‘xtating va olib tashlang, keyin dastlabki marshrutlar, firewall va DNS’ni qaytaring. OpenWrt’da `ifdown pwhome` faqat siz shu nom bilan yaratgan interfeysni to‘xtatadi. OpenClash uchun uni to‘xtating va avvalgi fayl hamda rejimini qaytaring. MikroTik’da o‘chirishdan oldin interfeys nomini tekshiring. To‘liq zaxira nusxasini tiklash keyingi o‘zgarishlarni ham bekor qiladi va routerni qayta ishga tushiradi. Avval `steps.txt` dagi alohida qadamlarni o‘qing.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoki [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
