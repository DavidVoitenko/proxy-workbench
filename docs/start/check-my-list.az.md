---
layout: guide
lang: az
title: "Öz proxy siyahımı yoxlayın"
description: "Siyahınızı yapışdırın və hansı proxy-lərin lazım olan saytı açdığını görün."
entrance: proxies
order: 21
---

# Öz proxy siyahımı yoxlayın

[English](check-my-list.md)

Əlinizdə proxy siyahısı var və onlardan hansının lazım olan saytı açdığını bilmək istəyirsiniz.

**Lazım olan düymə: Tap**

## Nə etməli

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

1. Proxy Workbench-i açın və soldan **Sources** (Mənbələr) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz şəkildə açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All public lists** (Bütün açıq siyahılar) seçimini söndürün. İndi tətbiq açıq siyahılardan heç nə əlavə etməyəcək.
3. **More settings** (Daha çox ayar) bölməsini açın. **Add your own list** (Öz siyahınızı əlavə edin) altında proxy-ləri hər sətirdə bir dənə olmaqla yapışdırın. Onlar `203.0.113.5:8080` və ya `socks5://203.0.113.5:1080` kimi görünür. **↑ Choose TXT file** (↑ TXT fayl seçin) düyməsini də basa bilərsiniz.
4. Soldan **Check** (Yoxlama) bölməsini seçin.
5. Yoxlamağa icazəniz olan saytın ünvanını yazın.
6. **Find** (Tap) düyməsini basın. Aşağıdakı sətir işləyən proxy-lərin sayını göstərir.
7. Onları götürmək üçün **Copy** (Kopyalayın) düyməsini basın və ya hər birinin sürətini görmək üçün soldan **Proxies** (Proxy-lər) bölməsini seçin.

![Mənbələr səhifəsi: qruplara bölünmüş açıq siyahılar, hər birinin öz keçidi](../assets/screenshots/open/sources.webp)

## Saytları saxtalaşdıran proxy-lər

Bəzi pulsuz proxy-lər yazdığınızı oxumaq üçün əsl saytın yerinə saxta surət göstərir. Tətbiq onları özü axtarır: saytınızı açan hər bir proxy-dən iki tanınmış saytın sertifikatını soruşur. Saxta sertifikat göstərən proxy “Forges websites: shows a false certificate” (“Saytları saxtalaşdırır: saxta sertifikat göstərir”) səbəbi ilə **Failed** (Alınmadı) bölməsinə düşür. Parol tələb etməyən saytlar üçün belə ondan istifadə etməyin.

## İşləmirsə

- **Proxy-lərinizin istifadəçi adı və parolu var.** Bu siyahı onları qəbul etmir. Onlarla qoşulmaq üçün [Öz proxy serverim](own-proxy.az.md), çoxlu sayda proxy yoxlamaq üçün isə [Mənim proxy-lərim](../proxies/personal.md) bölməsindən istifadə edin.
- **Tətbiq 20-də dayandı.** **Check** (Yoxlama) səhifəsində **More settings** (Daha çox ayar) bölməsini açın və **Stop after finding** (Tapıldıqdan sonra dayandır) sahəsinə siyahınızdakı proxy sayını yazın.
- **Heç nə tapılmadı.** Soldan **Proxies** (Proxy-lər) bölməsini seçin, **More settings** (Daha çox ayar) açın və səbəbləri görmək üçün **Failed** (Alınmadı) seçin. Sətirlərdə protokol yoxdursa, **Sources** (Mənbələr) bölməsində **More settings** (Daha çox ayar) açın və **Try HTTP, SOCKS4 and SOCKS5 for addresses without a protocol** (Protokolsuz ünvanlar üçün HTTP, SOCKS4 və SOCKS5 sına) seçimini işarələyin.
- **Sizin olmayan ünvanlar görünür.** Tətbiq əvvəl topladığı ünvanları yadda saxlayır.
- **Hər şey vaxtında yoxlanmadı.** Bu sürətli yoxlama üç dəqiqədən sonra dayanır. Uzun siyahı üçün **Check** (Yoxlama) səhifəsindəki **More settings** (Daha çox ayar) altında tam formadan istifadə edin. [Təlimat](../program/manual.en.md#check) bunu izah edir.
- **Soldakı adlar fərqlidir.** **Advanced mode** (Təkmil rejim) açıqdır. Bu səhifədə təsvir olunan sadə görünüşə qayıtmaq üçün yuxarıdakı düyməsinə basın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
