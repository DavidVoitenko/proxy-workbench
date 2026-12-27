---
layout: guide
lang: az
title: "Sürəti və ünvanı yoxlayın"
description: "Bir düymə serverin nə qədər sürətli olduğunu, saytların onun ünvanını necə gördüyünü və VPN-dən yan keçən trafikin olub-olmadığını göstərir."
entrance: open
order: 13
---

# Sürəti və ünvanı yoxlayın

[English](check-connection.md)

Qoşulmusunuz və serverin yaxşı olub-olmadığını bilmək istəyirsiniz? Bir düymə üç suala cavab verir: sürətlidirmi, saytlar onun ünvanını bəyənirmi və VPN-dən yan keçən nəsə varmı?

**Lazım olan düymə: Sürət və təmizlik**

## Kompüterdə

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

1. Proxy Workbench-i açın və soldan **Internet** (İnternet) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz şəkildə açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **Connect** (Qoşulun) düyməsini basın.
2. **Speed and cleanliness** (Sürət və təmizlik) düyməsini basın. Adətən yarım dəqiqə ərzində üç kart bir-bir dolur.
3. Kartlardan biri pis nəticə göstərir? Həmin kartda **Another server** (Başqa server) düyməsini basın. Tətbiq növbəti serverə keçir və yenidən yoxlayır.

<img src="../assets/screenshots/open/speed-check.webp" alt="Üç kart: sürət, təmiz ünvan, məlumat sızması" width="440">

## Android telefonda

1. [Workbench VPN](phone-android.az.md)-də **Qoşulub** yazısını gözləyin, sonra **Daha çox** və **Sürət və ünvan** bölmələrinə toxunun. Əsas səhifədəki trafik kartı da həmin səhifəni açır.
2. **Yoxlayın** düyməsinə toxunun. Bu, təxminən yarım dəqiqə çəkir və 25 MB-dək trafik sərf edir. Mobil internetdə tətbiq əvvəlcə icazə soruşur.
3. Nəticə pisdir? **Başqa server** düyməsinə toxunun və başqa ölkə və ya server seçin.

## Sözlər nə deməkdir

- **Sürət.** Ən yaxşı söz 4K video üçün kifayətdir, **Yaxşı** HD video üçün, **Yavaş** isə yalnız saytlar və mesajlar üçün yetərlidir.
- **Ünvanın təmizliyi.** Serverin ünvanı qara siyahıdadırmı və saytlar onu VPN hesab edirmi? Pulsuz serverlərdə bu tez-tez olur: ChatGPT və mağazalar robot olmadığınızı sübut etməyinizi istəyə bilər. Qara siyahıdadır? Başqa server seçin.
- **Məlumat sızması.** Saytlar VPN-dən yan keçən öz ünvanınızı görə bilirmi? **Məlumat sızması var** yazılıbsa, yenidən qoşulun. Problem qalırsa, başqa server seçin.
- **Öyrənmək olmadı, aydın deyil, yoxlanmayıb.** Bu, serverin günahı deyil: xidmət cavab verməyib və ya iki xidmət fərqli nəticə verib. Bir az sonra yenidən yoxlayın.

**Bilməli olduğunuz bir məqam.** Təmiz ünvan tanımadığınız şəxsi etibarlı etmir: pulsuz serverlərlə parol daxil etməyin və bank əməliyyatı aparmayın. Tətbiq serverin ünvanı barədə xarici xidmətlərdən soruşur. Hansı xidmətlər olduğunu [Məxfilik](../privacy.md) səhifəsi göstərir.

## İşləmirsə

- **Hansı serveri seçsəniz də hər şey yavaşdır.** Bağlantını kəsin və bir daha yoxlayın. Onda tətbiq adi internetinizi ölçəcək.
- **Ünvan təmiz olsa da sayt sizi qəbul etmir.** Sayt bütün məlumat mərkəzi ünvanlarını bloklaya bilər. Ev ünvanı olan [öz proxy serveriniz](own-proxy.az.md) daha tez-tez kömək edir.
- **Brauzerdə zənglər.** Telefondakı yoxlama brauzer daxilindəki sızmaları görə bilmir. Kompüterdəki yoxlama isə yalnız açdığınız brauzeri yoxlayır.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
