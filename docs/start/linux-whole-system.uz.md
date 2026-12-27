---
layout: guide
lang: uz
title: "Butun Linux’ni bitta manzil orqali yuborish"
description: "Sinov va tekshiruv bilan butun Linux tizimini bitta proksi yoki server manzili orqali yo‘naltiring."
entrance: expert
order: 36
---

# Butun Linux’ni bitta manzil orqali yuborish

[English](linux-whole-system.md)

Brauzer proksi sozlamalari terminal vositalari, fon xizmatlari va ko‘plab Linux ilovalarini to‘g‘ridan-to‘g‘ri qoldiradi. Tayyor buyruq va tekshiruv bilan butun Linux kompyuterini bitta manzil orqali yo‘naltirishingiz mumkin.

To‘liq himoya (`--device --kill-switch`) root sifatida ishlaydi va Linux yadrosi 5.12 yoki undan yangisini talab qiladi (avtomatik ishga tushish uchun esa `systemd`). Har bir foydalanuvchi alohida kalitlarni saqlaydi, shuning uchun har bir qadamda `sudo` ni qoldiring.

1. Root uchun Mihomo qismini o‘rnating: `sudo proxy-workbench unblock install`.
2. Manzilingizni saqlang (`socks5://user:pass@host:port`, `http://...` kabi proksi yoki `vless://...`, `wireguard://...` kabi server havolasi): `sudo proxy-workbench unblock add` buyrug‘ini bering, qatorni joylang va Ctrl+D bosing. Sxemasiz oddiy `host:port` proksi uchun `--kind socks5` yoki `--kind http` qo‘shing.
3. Aloqa uzilsa hamma narsa o‘zi qaytishi uchun avval besh daqiqalik sinovdan boshlang:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   SSH orqali ulanganda ilova SSH portini topadi va ochiq qoldiradi. Agar portni aniqlay olmasa, `--open-port 22` qo‘shing. Tekshirgandan keyin `--try-minutes 5` ni olib tashlang (yoki ommaviy serverlar uchun `--own` o‘rniga `--auto --agree` qo‘ying).
4. Ikkinchi terminalda holatni va ko‘rinadigan chiqish manzilini tekshiring:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. `Ctrl+C` yoki `sudo proxy-workbench unblock down` bilan uzing. Linux bilan avtomatik ishga tushirish uchun:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

Oynali Linux ish stolida (desktop) buning o‘rniga **Internet → All ways and settings → Entire computer** (Barcha usullar va sozlamalar → Butun kompyuter) bandini yoqing (`polkit`/`pkexec` kerak bo‘ladi; [VPN orqali nimalar o‘tishini tanlash](whole-computer.uz.md) sahifasiga qarang).

## Ishlamasa

- **Boshqa VPN (WireGuard, Tailscale) faol.** `--device` o‘sha tunnel saqlanib qolishi uchun rad etadi; avval uni o‘chiring yoki to‘g‘ridan-to‘g‘ri SSH orqali kiring.
- **Root kalit yo‘q deyapti.** `add` buyrug‘ini `sudo` siz ishlatish kalitlarni oddiy foydalanuvchiga saqlagan; `sudo proxy-workbench unblock add` buyrug‘ini bajaring.
- **Kiruvchi xizmat porti ochiq qolishi kerak.** `--open-port PORT` qo‘shing (xostning o‘zidagi TCP; Docker konteynerlari kill switch orqali bloklangan holda qoladi).
- **Batafsil ma’lumot.** [Ekransiz Linux server](../vpn/linux-server.md) sahifasiga qarang.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
