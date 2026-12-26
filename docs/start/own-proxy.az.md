---
layout: guide
lang: az
title: "Öz proxy serverimlə qoşulmaq"
description: "Satıcının göndərdiyini yapışdırın. Tətbiq proxy-ni saytlarınızda yoxlayır və qoşulur."
entrance: open
order: 10
---

# Öz proxy serverimlə qoşulmaq

[English](own-proxy.md)

Proxy almısınız və kompüterin ya da telefonun VPN kimi onun vasitəsilə internetə çıxmasını istəyirsiniz. Heç nəyi yenidən yazmaq lazım deyil: tətbiq sətri, cədvəli, “Login: … Password: …” olan məktubu və Telegram linkini oxuyur.

**Lazım olan düymə: Check and connect (Yoxlayın və qoşulun)**

## Kompüterdə

1. Satıcının göndərdiyi hər şeyi kopyalayın.
2. Proxy Workbench-i açın və soldan **Internet** (İnternet) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. **I have my own proxy** (Öz proxy serverim var) düyməsinə basın və kopyaladığınızı sahəyə yapışdırın.
4. **Check and connect** (Yoxlayın və qoşulun) düyməsinə basın. Tətbiq proxy-nin növünü tapır, onunla saytların açıldığını yoxlayır və qoşulur.
5. **You are connected** (Qoşulmusunuz) yazısını görəndə ölkəyə baxın. Satıcının mesajında bir ölkə yazılıbsa və saytlar başqasını görürsə, tətbiq bunu bildirir.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="Sahədə satıcının mesajı, altında Yoxlayın və qoşulun düyməsi" width="440">

## Telefonda

- **Android:** [Workbench VPN](phone-android.az.md) tətbiqində **Daha çox**, sonra **Öz serveriniz və ya proxy** bölməsinə toxunun. Sətri yapışdırın və **Yoxlayın və qoşulun** düyməsinə toxunun.
- **iPhone:** proxy-ni kompüterdə əlavə edin, sonra [kodla ötürün](phone-iphone.az.md#3-öz-proksimlə).

## Bir ünvan, yoxsa çox

- **Bir neçə proxy.** Hamısını hər sətirdə bir dənə olmaqla yapışdırın. Tətbiq ən sürətlisini istifadə edir və biri işləməyəndə digərinə keçir. Sizin proxy-lərinizin heç biri cavab vermədikdə, pulsuz server götürməzdən əvvəl soruşur.
- **Həmişə eyni ünvan.** **All ways and settings** (Bütün üsullar və ayarlar) → **For experienced people** (Təcrübəli istifadəçilər üçün) → **My servers** (Serverlərim) bölməsini açın və bir proxy-nin yanındakı **Use** (İstifadə et) düyməsinə basın. Tətbiq həmin proxy-də qalır.
- **Hər bağlantı üçün yeni ünvan.** Bu, brauzer üçün deyil, proqramlar üçündür: [Proqramım üçün bir ünvan](one-address.az.md).
- **Uzun siyahını öz saytınızda yoxlayın.** Baxın: [Öz siyahımı yoxla](check-my-list.az.md).

**Bilməli olduğunuz bir məqam.** Hansı saytları açdığınızı satıcı görür. Adi proxy şifrələmə etmir, ona görə internet provayderiniz və Wi-Fi sahibi də onları görür.

## İşləmədisə

- **“Wrong login or password” (Yanlış giriş adı və ya şifrə).** Onları yenidən kopyalayın. Bəzi satıcılar yalnız öz saytlarındakı hesabınızda yazdığınız internet ünvanından girişə icazə verir.
- **Proxy cavab vermir.** Hesabınızda onun ödənildiyini və aktiv olduğunu yoxlayın.
- **Tətbiq proxy-nin növünü soruşur.** Satıcının mesajında HTTP, HTTPS və ya SOCKS5 axtarın və onu seçin.
- **SOCKS4.** VPN bu köhnə növdən istifadə edə bilmir. Satıcıdan SOCKS5 istəyin.
- **Sayt ünvanı qəbul etmir.** Eyni proxy-dən çox adam istifadə edir. Başqa ünvan istəyin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
