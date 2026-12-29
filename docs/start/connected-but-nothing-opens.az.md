---
layout: guide
lang: az
title: "Qoşulub, amma heç nə açılmır"
description: "VPN aktiv olduğunu göstərir, amma səhifələr boş qalırsa, yoxlamaq üçün beş səbəb."
entrance: both
order: 1.5
---

# Qoşulub, amma heç nə açılmır

[English](connected-but-nothing-opens.md)

Tətbiq qoşulduğunu yazır, amma səhifələr yenə yüklənmir. Siyahı ilə aşağı gedin və uyğun gələn ilk səbəbdə dayanın.

**Lazım olan düymə: Sürət və təmizlik**

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

## 1. İnternetin özü

**Disconnect** (Bağlantını kəsin) düyməsini basın və istənilən saytı açın.

- İndi də heç nə açılmır? Wi-Fi-ı, kabeli və ya tarif balansınızı yoxlayın.
- Kafe, otel və ya vağzal şəbəkəsi əvvəlcə giriş və ya ödəniş tələb edə bilər. Bunu brauzerdə edin, sonra yenidən **Connect** (Qoşulun) düyməsini basın.

## 2. Tarix və saat

Saat səhv olanda saytlar və serverlər cavab vermir. Tətbiq bunu bildirir və **Open date and time** (Tarix və saatı aç) düyməsini göstərir. Vaxtı düzəldib yenidən qoşulun.

## 3. Server

Böyük sətri oxuyun. Pulsuz server qoşulduqda işləyib bir dəqiqə sonra dayana bilər.

- **Weak connection** (Zəif bağlantı): bir dəqiqə gözləyin, tətbiq başqa server seçir.
- **You are connected** (Qoşuldunuz): **Speed and cleanliness** (Sürət və təmizlik) düyməsini basın, sonra pis nəticəli kartda **Another server** (Başqa server) seçin. [Kartlar nə deməkdir](check-connection.az.md).
- **On, without a server** (Serversiz aktivdir): arada server yoxdur, ona görə blokların yalnız bir hissəsi aşılır. **Connect through a server** (Server üzərindən qoşul) düyməsini basın.

## 4. Başqa VPN və ya filtr

İki VPN bir-birinə mane olur. [O birini söndürün](turn-off-vpn.az.md). İş VPN-i fərqlidir: onu aktiv saxlayın və müdaxilə etməyin. Öz veb filtri olan antivirus da mane ola bilər.

## 5. Yalnız bir proqram və ya bir sayt

- Bir proqram açılmır, brauzer açılır: [**Entire computer** (Bütün kompüter)](whole-computer.az.md) seçimini yandırın.
- Bir sayt açılmır: **All ways and settings** (Bütün yollar və ayarlar), sonra **Find out why a site does not open** (Saytın niyə açılmadığını öyrənin) düymələrini basın. Saytın özü serverin ünvanını qəbul etməyə bilər.
- Brauzer açılmır, başqa proqramlar açılır: brauzerdəki proxy və ya VPN genişlənmələrini söndürün.

Android telefonda **Daha çox → Kömək → Hər şey qaydasındadır?** bölməsini açın: əvvəlcə nəyi düzəltmək lazım olduğunu deyir. Ekranda başqa mesaj var? Onu [İşləmir](it-does-not-work.az.md) səhifəsində axtarın.

Pulsuz serverlər tanımadığınız şəxslərə məxsusdur. Onları bir-bir yoxlayarkən bank açmayın və parol yazmayın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
