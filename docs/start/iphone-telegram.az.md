---
layout: guide
lang: az
title: "Telegram Mini App vasitəsilə iPhone-da pulsuz VPN"
description: "Bir toxunuşlu iPhone səhifəmiz Safari-də və Telegram daxilində necə işləyir, VPN tətbiqindən əvvəl niyə Safari açılır və Telegram bloklandıqda nə etməli."
entrance: open
order: 14.8
---

# Telegram Mini App vasitəsilə iPhone-da pulsuz VPN

[English](iphone-telegram.md)

Telegram təkbaşına iPhone-da VPN-i yandıra bilmir: Apple buna yalnız quraşdırılmış tətbiqlər üçün icazə verir. Telegram Mini App hətta başqa tətbiqi birbaşa aça da bilmir, çünki Telegram yalnız adi `http` və `https` keçidlərini açmağa imkan verir.

Bizim [iPhone VPN səhifəmiz](https://proxyworkbench.com/iphone.az.html) server və ya bot backend-i olmadan həm birbaşa Safari-də, həm də Telegram Mini App kimi işləyir.

## Necə qoşulmalı

1. [iPhone VPN səhifəsini](https://proxyworkbench.com/iphone.az.html) açın (və ya dərc edildikdən sonra Telegram daxilində layihə botundan açın).
2. **Karing**, **Hiddify** və ya **Happ** seçin və hələ yoxdursa, App Store-dan quraşdırın.
3. Ölkə seçin (öz ölkənizdən qaçının) və ya **All countries** (Bütün ölkələr) seçimini saxlayın.
4. **Add to Karing** (Karing-ə əlavə et) və ya seçdiyiniz tətbiqə toxunun.
   - **Safari**-də brauzer dərhal tətbiqi açmağı soruşur.
   - **Telegram**-da əvvəlcə bir düymə ilə Safari açılır. Orada **Open** (Aç) düyməsinə toxunun, sonra sorğuda təsdiqləyin.
5. Tətbiqdə abunəliyin əlavə edilməsini təsdiqləyin və qoşulma düyməsinə basın. İlk dəfə iPhone VPN konfiqurasiyasına icazə istəyir: **Allow** düyməsinə toxunun və giriş kodunuzu daxil edin.

Hər tətbiq üçün tam addım-addım ekran şəkilləri və problemlərin həlli üçün baxın: [Kompütersiz iPhone-da pulsuz VPN](iphone-without-computer.az.md), [beş pulsuz tətbiq cədvəli](iphone-apps.az.md) və [iPhone üsul seçicisi](iphone.az.md).

## Təhlükəsizlik və məxfilik

- Pulsuz serverləri yad adamlar işlədir və hansı saytları açdığınızı görürlər. Onlarla şifrə daxil etməyin və bankınızı açmayın.
- **Tətbiqləri başqaları hazırlayır.** App Store-da tərtibatçının adını yoxlayın (Karing üçün Supernova Nebula LLC, Hiddify üçün Holistic Resilience, Happ üçün Flyfrog LLC).
- **Telegram-dan heç nə oxunmur.** Səhifəmiz `telegram.org`-dan heç bir xarici skript yükləmir. Telegram daxilində açıldıqda Telegram başlatma məlumatlarını (ad, hesab ID-si və dil) dərhal səhifə ünvanından silir, onları heç vaxt oxumur və layihəyə heç nə göndərmir. Səhifə və server siyahısı yüklənərkən GitHub, istənilən sayt kimi, IP ünvanınızı görür.

## Telegram açılmır?

Telegram-ın özü bloklandıqda Mini App yüklənə bilmir. [iPhone VPN səhifəsini](https://proxyworkbench.com/iphone.az.html) birbaşa Safari-də açın, ya da pulsuz SOCKS5 proksiləri və kompüterdəki yerli körpü üçün [Telegram üçün işləyən pulsuz proksi](free-telegram-proxy.az.md) səhifəsinə baxın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
