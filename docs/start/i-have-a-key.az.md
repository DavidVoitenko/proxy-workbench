---
layout: guide
lang: az
title: "Öz serverinizi qoşun"
description: "Öz serverinizin VLESS, Shadowsocks, Trojan və digər keçidini yapışdırın və qoşulun."
entrance: expert
order: 30
---

# Öz serverinizi qoşun

[English](i-have-a-key.md)

Başlamaq üçün bu lazım deyil: [bir düymə](connect.az.md) pulsuz serverləri özü tapır. VPN almısınız? Onda həmin VPN-in tətbiqindən istifadə edin. Bu səhifə server işlədən insanlar üçündür.

Server sizə `vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://` və ya `wireguard://` ilə başlayan keçid verir. `https://` ilə başlayan keçid birdən çox server gətirə bilər. Hələ serveriniz yoxdur? [Proqram birini qurur](own-server.az.md).

**Lazım olan düymə: Check and connect (Yoxla və qoşul)**

## Nə etməli

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

1. Sətri ilk hərfdən sonuncuya qədər bütöv kopyalayın.
2. Proxy Workbench-i açın və soldan **Internet** (İnternet) bölməsini seçin. Proqram hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz şəkildə açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. **I have my own proxy** (Öz proxy-m var) düyməsinə basın və sətri yapışdırın. Sahə server keçidlərini də qəbul edir və proqram nəyi tanıdığını göstərir.
4. **Check and connect** (Yoxla və qoşul) düyməsinə basın.
5. **You are connected** (Qoşuldunuz) yazısını görəndə əvvəllər açılmayan saytı açın.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Yapışdırılmış keçid olan sahə və Check and connect düyməsi" width="440">

**Bilməli olduğunuz bir məqam.** Serverinizin hostinq şirkəti trafikinin hara getdiyini görür. Keçid serverinizi açır: onu yalnız özünüzdə saxlayın.

## Bir neçə server

- İstədiyiniz qədər yapışdırın. Proqram ən sürətlisini götürür və biri işləmədikdə növbətisinə keçir.
- Öz serverləriniz həmişə pulsuz olanlardan əvvəl gəlir.
- `https://` keçidi server bunu göndərirsə, nə qədər trafik qaldığını və nə vaxt bitdiyini də göstərir.
- Onları telefona köçürmək istəyirsiniz? Baxın: [Android](phone-android.az.md) və [iPhone](phone-iphone.az.md).

## İşləmədisə

- **Proqram sətri tanımır.** Bir hissəsi çatmır. Yenidən kopyalayın.
- **Bu bir fayl və ya kvadrat kodlu şəkildir.** Android telefonda **Daha çox**, sonra **Öz serveriniz və ya proxy** və **QR kodu skan et** bölməsinə toxunun. Kompüterdə keçidi mətn kimi yapışdırın. Adı `.pwopen` ilə bitən fayl da elə orada açılır: telefonda **Faylı açın** düyməsinə toxunun, kompüterdə **What else fits** (Başqa nə uyğun gəlir), sonra **Open the file** (Faylı aç) düyməsinə basın.
- **Heç bir server cavab vermədi.** Server sönülüdür və ya burada bloklanıb. Hostinq şirkətinin panelində yoxlayın və ya [yenidən qurun](own-server.az.md).
- **Server sizi rədd etdi.** Keçid köhnəlib. Serverdən yenisini götürün.
- **İstifadəçi adı və şifrəsi olan proxy-niz var.** Baxın: [Öz proxy-m](own-proxy.az.md).

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-da layihəyə yazın.
