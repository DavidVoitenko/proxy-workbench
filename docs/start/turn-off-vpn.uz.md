---
layout: guide
lang: uz
title: "Istalgan VPNni qanday o‘chirish yoki olib tashlash mumkin"
description: "iPhone, Android, Windows yoki Mac’da VPNni o‘chiring yoki olib tashlang, internet yo‘qolgan bo‘lsa, uni qaytaring."
entrance: both
order: 6
---

# Istalgan VPNni qanday o‘chirish yoki olib tashlash mumkin

[English](turn-off-vpn.md)

VPNni o‘chirish uni qurilmada qoldiradi. Olib tashlash esa uni o‘chirib yuboradi. Pulli reja ikkala holda ham davom etadi: [uni qanday bekor qilish](cancel-vpn-subscription.uz.md)ga qarang. Qurilma ishxona yoki o‘qish joyingizdan berilganmi? Avval unga qaraydigan odamlardan so‘rang.

## iPhone va iPad

1. **Settings → General → VPN & Device Management** bo‘limini oching.
2. VPNni o‘chirish uchun uni o‘sha yerda uzing.
3. Olib tashlash uchun uning yonidagi “i” belgisini, keyin **Delete VPN** tugmasini bosing va tasdiqlang ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)).
4. VPN ilovasini ham o‘chiring: uning belgisini bosib turing, **Remove App**ni tanlang va o‘chirib tashlang ([Apple](https://support.apple.com/en-us/101550)).

## iPhone’da VPN o‘zi yoqilib qolmoqda

- **Connect On Demand.** VPN yonidagi “i” belgisini bosing. Agar **Connect On Demand** ko‘rinsa, uni o‘chiring.
- **Ilova.** VPN ilovasi VPNni qayta qo‘shishi mumkin. Uning ichida avtomatik ulanishni o‘chiring yoki ilovani o‘chirib tashlang.
- **Profil.** **Settings → General → VPN & Device Management** bo‘limida kerak bo‘lmagan profilni bosing, keyin **Delete Profile**ni tanlang va iPhone’ni qayta ishga tushiring. Profil bilan birga kelgan sozlamalar va ilovalar ham o‘chiriladi ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).

## Android

1. **Settings → Network & internet → VPN** bo‘limini oching. Telefonlarga qarab nomlar farq qilishi mumkin: topa olmasangiz, sozlamalarda “VPN” deb qidiring.
2. VPN yonidagi tishli g‘ildirakni bosing. VPNni o‘chiring. **Doim yoqilgan VPN** yoqilganmi? Uni ham o‘chiring.
3. Uni olib tashlash uchun **Forget** tugmasini bosing ([Google](https://support.google.com/android/answer/9089766)).
4. U ilova bilan birga kelganmi? **Google Play**’da profil rasmingizni, **Manage apps & devices**, **Manage** bo‘limini bosing, ilovani tanlang va **Uninstall**ni bosing ([Google](https://support.google.com/googleplay/answer/13627402)).

## Windows

1. O‘chirish uchun vazifalar panelidagi tarmoq belgisini tanlang va VPNni o‘chiring. Xuddi shu VPNlar **Settings → Network & internet → VPN** bo‘limida ham bor ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)).
2. O‘z dasturiga ega VPN: **Settings → Apps → Installed apps** bo‘limini oching, uni toping, uch nuqtani bosing va **Uninstall**ni tanlang ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)).
3. Windows’ga qo‘lda qo‘shilgan ulanishni PowerShell’da olib tashlash mumkin: `Get-VpnConnection` nomlarni ko‘rsatadi, `Remove-VpnConnection -Name "the name"` bittasini olib tashlaydi ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)).

## Mac

1. **System Settings**ni oching va chap tomondan **VPN**ni bosing. Kalitni o‘chiring.
2. Olib tashlash uchun uning yonidagi “i” belgisini, keyin **Remove Configuration**ni bosing ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)). **Connect on demand** ham o‘sha sahifada: VPN qaytib kelaversa, uni o‘chiring.
3. Profil: **System Settings → General → Device Management**, uni tanlang va olib tashlang ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).
4. Ilova: o‘z o‘chirish dasturi bo‘lsa uni ishga tushiring, bo‘lmasa **Applications**dan Trash’ga sudrab tashlang ([Apple](https://support.apple.com/en-us/102610)).

## VPNdan keyin internet yo‘qoldi

VPN o‘zidan keyin proksi yoki DNS sozlamasini qoldirishi mumkin. Avval kompyuterni qayta ishga tushiring, keyin bu yerga qarang. Ish kompyuterida bu sozlamalar ataylab qo‘yilgan bo‘lishi mumkin.

- **Windows, proksi.** **Settings → Network & internet → Proxy**: **Use a proxy server** yonidagi **Set up**ni bosing, uni o‘chiring va **Save**ni bosing. **Use setup script** uchun ham xuddi shunday qiling ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)).
- **Windows, DNS.** **Settings → Network & internet → Wi-Fi** yoki **Ethernet**, tarmog‘ingizni oching, **IP assignment** yonidagi **Edit**ni bosing, <strong>Automatic (DHCP)</strong>ni tanlang va **Save**ni bosing ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)). Avval eski qiymatlarni yozib oling.
- **Mac, proksi.** **System Settings → Network**, ulanishingiz, **Details → Proxies**: o‘zingiz sozlamagan proksilarni o‘chiring va **OK**ni bosing.
- **Mac, DNS.** O‘sha **Details**, keyin **DNS**: o‘zingiz qo‘shmagan serverni tanlang va minus tugmasini bosing ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac)).

## Agar VPN Proxy Workbench bo‘lgan bo‘lsa

- **Disconnect** (Uzish) dastur o‘zgartirgan internet sozlamalarini qaytaradi.
- Nosozlikdan keyin dasturni qayta ishga tushiring. Agar u sozlamalar qaytmaganini aytsa, **Details** (Batafsil), keyin **Restore the settings** (Sozlamalarni tiklash)ni bosing.
- Butun kompyuter uchun shifrlangan DNSni yoqqanmisiz? **Put the previous settings back** (Oldingi sozlamalarni qaytarish)ni bosing.
- Hammasini olib tashlash uchun [Dasturni olib tashlash](remove-the-app.uz.md) ko‘rsatmasiga amal qiling.

Dastur faqat o‘z o‘zgarishlarini qaytaradi. Boshqa VPN qoldirgan narsalarni yuqoridagi kabi qo‘lda olib tashlaysiz.

Biror narsa ishlamayaptimi? Sun’iy intellektdan so‘rang yoki loyihaga [Telegram](https://t.me/david1799) yoxud [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) orqali yozing.
