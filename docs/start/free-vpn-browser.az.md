---
layout: guide
lang: az
title: "Chrome, Edge və Firefox üçün pulsuz VPN genişlənməsi"
description: "Masaüstü proqram quraşdırmadan və administrator hüququ olmadan Chrome, Edge, Brave, Opera və Firefox üçün açıq mənbəli brauzer genişlənməsini yükləyin."
entrance: open
order: 66
---

# Chrome, Edge və Firefox üçün pulsuz VPN genişlənməsi

[English](free-vpn-browser.md)

Proxy Workbench brauzer genişlənməsi yalnız bu brauzeri yoxlanmış pulsuz proksilərdən, öz proksinizdən və ya yerli şlüzdən keçirir. Pulsuzdur, açıq mənbəlidir, hesab istəmir və masaüstü proqram quraşdırmadan, administrator hüququ olmadan işləyir.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.az.html">Proxy Workbench-i yükləyin</a></p>

## Brauzer genişlənməsini necə yükləməli

1. [Genişlənmə təlimatından](extension.az.md#arxivi-yükləyin) brauzeriniz üçün ZIP arxivini yükləyin (Chrome/Edge/Brave/Opera/Vivaldi/Yandex və ya Firefox 109+) və yerində saxlayacağınız bir qovluğa çıxarın.
2. **Chrome, Edge, Brave, Opera:** `chrome://extensions` (yaxud `edge://extensions`, `brave://extensions`, `opera://extensions`) ünvanını açın, **Developer mode** seçimini yandırın, **Load unpacked** düyməsinə klikləyin və `manifest.json` olan qovluğu seçin.
3. **Firefox:** `about:debugging#/runtime/this-firefox` ünvanını açın, **Load Temporary Add-on** düyməsinə klikləyin və `manifest.json` faylını seçin (Firefox bağlananda müvəqqəti əlavələri silir, ona görə yenidən açdıqda təkrar yükləyin).
4. Genişlənmə işarəsinə klikləyin, **Yoxlanmış pulsuz** (yaxud **Öz proksim** / **Şlüz**) seçin, **Ölkə** göstərin və **Qoşulun** düyməsinə basın.
5. Pulsuz proksi xəbərdarlığını bir dəfə oxuyun, nişanda **ON** yazısını gözləyin, işiniz bitəndə **Bağlantını kəsin** düyməsinə basın.

Pulsuz proksilər tanımadığınız şəxslərə məxsusdur və yalnız `https://` və `wss://` ötürür (seçilmiş saytlarda adi `http://` bloklanır). Onlardan heç vaxt parol daxil etməyin və bankı açmayın ([Bu nə qədər təhlükəsizdir?](is-it-safe.az.md)). Həmçinin **Yalnız bu sayt**, **Yalnız bu vərəq** (Firefox), **Yalnız siyahıdakı saytlar**, **Proksidən yan keç** və **Qoşulduqda WebRTC-ni məhdudlaşdır** seçimlərindən istifadə edə bilərsiniz ([tam təlimat](extension.az.md)).

## Brauzer genişlənməsi kompüterdəki digər proqramları qoruyurmu?

Xeyr. Brauzer genişlənməsi yalnız həmin brauzer üçün proksidir, bütün cihaz üçün VPN deyil. Digər brauzerlər və masaüstü proqramlar birbaşa işləyir. Bütün kompüter üçün masaüstü tətbiqi quraşdırın ([Qoşulma təlimatı](connect.az.md), [Bütün kompüter](whole-computer.az.md)).

## Niyə hələ Chrome Web Store və ya Firefox Add-ons mağazasında yoxdur?

Genişlənmə hələ brauzer mağazalarında yayımlanmayıb, ona görə onu rəsmi ZIP arxivindən əl ilə yükləyirsiniz. Yeniləmələr avtomatik gəlmir: yeni arxivi yükləyin, faylları eyni qovluqda əvəz edin və genişlənmə kartını yeniləyin.

## Bəs Mac-də Safari?

Heç bir arxiv Safari-də işləmir, çünki Safari ayrıca native genişlənmə və Apple imzası tələb edir. Bunun əvəzinə Mac masaüstü tətbiqini quraşdırın; Safari onun sistem proksisindən avtomatik istifadə edir ([Mac-də Safari təlimatı](safari-mac.az.md)).

## İşləmirsə

- **Developer mode yandırılmır.** Şirkət və ya məktəb siyasəti bu brauzerdə əl ilə yüklənən genişlənmələri bloklayır.
- **12 cəhddən sonra işləyən proksi tapılmadı.** Başqa ölkə seçin, **Siyahını yenilə** düyməsinə klikləyin və ya sonra yenidən yoxlayın.
- **Bankınız və ya yerli sayt açılmır.** Onun domenini **Proksidən yan keç** siyahısına əlavə edin və **Saxlayın** düyməsinə klikləyin.
- **GitHub və güzgülər bloklanıb.** Bunun əvəzinə **Öz proksim** və ya yerli **Şlüz** rejimindən istifadə edin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
