---
layout: guide
lang: az
title: "Serveri özü dəyişən iPhone VPN-i"
description: "Pulsuz tətbiqə bir dəfə profil əlavə edin. Bundan sonra server siyahısı avtomatik yenilənəcək və tətbiq özü işlək serverə keçəcək."
entrance: open
order: 14.05
---

# Serveri özü dəyişən iPhone VPN-i

[English](iphone-auto-switch.md)

Pulsuz server istənilən an cavab verməyə bilər. Profilimizi əlavə etdikdə tətbiq əvvəlcədən yoxlanmış 48-dək server arasından seçim edə bilir. Tətbiq onları yoxlayıb işlək serverə keçir. Profil də özü yenilənir.

## [QR · Telefon və digər cihazlar](phone-iphone.az.md)

**Telefon və digər cihazlar → iPhone və Apple TV → Serveri avtomatik dəyişən VPN**

iPhone və ya iPad-ə pulsuz sing-box tətbiqini quraşdırın. Tətbiqdə “Yeni profil” → “QR kodu skan et” seçimini açın. Profili yadda saxlayın və VPN-ə icazə verin. Mac-də sing-box tətbiqində Remote tipli yeni profil yaradın və keçidi ora yapışdırın.

## Necə quraşdırmalı?

Safari-də [iPhone üçün VPN səhifəsini](https://proxyworkbench.com/iphone.az.html) açın.

1. “**sing-box tətbiqini App Store-dan quraşdır**” düyməsinə toxunun. Tətbiq artıq quraşdırılıbsa, növbəti addıma keçin.
2. “**Bütün ölkələr**” seçimini saxlayın və ya “**Ölkə seç**” düyməsinə toxunun. “**sing-box tətbiqinə əlavə et**”, sonra **Open** düyməsinə toxunub profilin əlavə edilməsini təsdiqləyin. sing-box-da **Import**, sonra **Create** düyməsinə toxunun.
3. İlk dəfə sing-box-da **Install Network Extension**, sonra **Allow** düyməsinə toxunun və iPhone-un passcode kodunu daxil edin. Yeni profili seçin və ▶︎ düyməsinə toxunun. Quraşdırma səhifəsində “**VPN-i yoxla**” düyməsinə toxunun.

Ayrı-ayrı saytlar üçün ölkə seçmək və ya reklamları bloklamaq istəyirsiniz? 2-ci addımda “**Bütün ölkələr**” seçimini saxlayın və “**Tənzimlənən profil**” xanasını işarələyin. Əvvəlcə bu xana boş olur. Səhifə GitHub-dakı siyahını yoxlayır. Profil tapılmazsa, adi profil seçilmiş qalır. Yenidən adi profili seçmək üçün işarəni götürün.

Karing, Hiddify və ya Clash Mi də seçə bilərsiniz. Düymədə seçdiyiniz tətbiqin adı görünəcək. “**Tənzimlənən profil**” seçimi sing-box və Clash Mi-də var.

## Eyni profildə parametrləri dəyişmək

sing-box 1.14-də **Groups** bölməsini, Clash Mi-də isə proksi qruplarını açın. Köhnə ünvandakı adi profil dəyişmir. “**Tənzimlənən profil**” əlavə serverləri yoxlayır və VPN ilə GitHub-dan reklam siyahısını yükləyir. Siyahı əlçatan olmasa, profil ilk dəfə işə düşməyə bilər.

- “**Ölkə**” qrupunda əvvəlcə “**Ən sürətli**” seçilir. Hər bayraq həmin ölkədə ən azı iki server olduğunu göstərir. Tətbiq onların arasından birini seçir. Ölkə adları indi profilin dilində göstərilir. Yeniləmədən sonra köhnə ölkə kodunun yerinə “**Ən sürətli**” seçilərsə, ölkəni adı ilə yenidən seçin. Sayt qrupları da “**Hamısı kimi**” seçiminə qayıda bilər.
- **Saytlar** üçün ayrıca qruplar var: YouTube, Instagram və Facebook, TikTok, X, Telegram, “**ChatGPT və digər süni intellekt**”, “**Film və video**”, “**Musiqi**”, “**Oyunlar**”. Ölkə seçin və ya “**Hamısı kimi**” seçiminə qayıdın.
- “**Reklam və izləmə**” qrupunda əvvəlcə “**Göstər**” seçilir. Siyahıdakı ünvanlara qoşulmağın qarşısını almaq üçün “**Blokla**” seçin. Videonun içindəki reklamlar yenə göstərilə bilər.
- “**Banklar və mağazalar**” qrupunda əvvəlcə “**VPN ilə**” seçilir. Burada və ya sayt qrupunda “**Birbaşa**” seçsəniz, həmin saytlar IP ünvanınızı görəcək. Siyahılarda yalnız məlum domen adları var. Digər ünvanlar və IP ilə qoşulan tətbiqlər VPN-dən istifadə etməyə davam edir.
- “**İkiqat qoruma**” əvvəlcə sönülü olur. sing-box-un əsas ekranında **Mode** bölməsindən, Clash Mi-də isə “**İkiqat qoruma**” qrupundan istifadə edin. Bu seçimi yandıranda yeni bağlantılar müxtəlif ölkələrdəki iki serverdən keçir. Ölkə seçimi və birbaşa qoşulma istisnaları müvəqqəti olaraq qüvvədən düşür. sing-box-da reklamların bloklanması da dayanır. Uyğun server cütü tapılanadək saytlar açılmır. Serverlərin eyni şəxsə məxsus olduğuna işarə edən əlamətləri yoxlayırıq, amma hər serverin kimə məxsus olduğunu təsdiqləyə bilmirik.

Rejimi dəyişdikdən sonra mövcud bağlantıları bağlayıb saytı yenidən açın. İlkin parametrlərə qayıtmaq üçün ikiqat qorumanı söndürün və hər qrupda birinci bəndi seçin. Əlavə yoxlamaları və siyahının yüklənməsini dayandırmaq üçün adi profilə qayıdın.

## VPN özü qoşulsun deyə

sing-box-da **Settings** → **On Demand Rules** bölməsini açın və **Always On** seçin. iPhone yuxu rejimindən çıxanda və şəbəkə dəyişəndə VPN-ə yenidən qoşulacaq. [VPN-in avtomatik qoşulması](iphone-auto-vpn.az.md) təlimatına baxın.

## Bilmək faydalıdır

- VPN qoşulu olanda server cavab verməsə, işlək server tapılanadək saytlar açılmır. Yalnız özünüz “**Birbaşa**” seçdiyiniz saytlar istisnadır.
- Eyni Wi-Fi şəbəkəsindəki printerdən və televizordan istifadə edə bilərsiniz.
- Serverləri tanımadığınız şəxslər idarə edir. Onlar hansı saytları açdığınızı görürlər. Bu serverlərlə qoşulduqda parol daxil etməyin və bank xidmətlərindən istifadə etməyin. Tətbiqləri başqa tərtibatçılar hazırlayıb.

## İşləmirsə

- **Ölkə dəyişmədi?** Server öz ölkənizdə ola bilər. sing-box-da profili və VPN düyməsini yoxlayın. Başqa ölkə seçib “**VPN-i yoxla**” düyməsinə yenidən toxunun.
- **İnternet yoxdur?** Wi-Fi şəbəkəsinə qoşulun və ya mobil interneti yandırın, sonra “**VPN-i yoxla**” düyməsinə toxunun.
- **Siyahı bir gündən çoxdur yenilənməyib?** “**Siyahını yenilə**” düyməsinə toxunub sing-box-da profili yeniləyin.
- **Düyməyə toxunanda heç nə açılmadı.** Əvvəlcə tətbiqi quraşdırın, sonra yenidən toxunun.
- **Səhifədə siyahı yüklənmir.** Səhifənin aşağısında “**Düymə işləmədi?**” bölməsini açın. Profilin ünvanını kopyalayıb özünüz tətbiqə yapışdırın.
- **Tətbiqdə köhnə serverlər qalıb.** sing-box-da profili açıb **Auto Update** seçimini yandırın.

Bu ünvanlar bütün ölkələr üçün adi profilə aiddir. Bir ölkə və ya idarəetmə seçimli profil üçün əvvəlcə seçiminizi edin, sonra quraşdırma səhifəsindəki keçidi köçürün.

sing-box, Karing və Hiddify üçün profilin ünvanı `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json`, Clash Mi üçün isə `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml` ünvanıdır.

Həmçinin baxın: [iPhone-da kompütersiz VPN](iphone-without-computer.az.md) · [iPhone üçün pulsuz tətbiqlər](iphone-apps.az.md).

VPN-i sing-box-da söndürün. Yenidən qoşularsa, VPN ayarlarında tələb üzrə qoşulmanı söndürün.

[Proxy Workbench-i əsas ekrana əlavə et](iphone-home-screen.az.md) · [Tətbiqsiz və App Store olmadan](iphone-built-in-vpn.az.md) · [Telegram](iphone-telegram.az.md)

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə layihəyə yazın.
