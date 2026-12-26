---
layout: guide
lang: az
title: "Bir düyməli brauzer genişlənməsi"
description: "Yalnız bu brauzeri yoxlanmış pulsuz proxy-lərdən, öz proxy-nizdən və ya yerli şlüzdən keçirmək üçün genişlənməni Chrome, Edge, Brave, Opera və ya Firefox-a yükləyin."
entrance: open
order: 12
---

# Bir düyməli brauzer genişlənməsi

[English](extension.md)

Genişlənmə heç nə quraşdırıla bilməyən kompüter üçündür. Yalnız bu brauzerin ünvanını dəyişir və administrator hüququ tələb etmir.

**Lazım olan düymə: Connect**

## Arxivi yükləyin

- Chrome, Edge, Brave və Opera üçün: [proxy-workbench-extension-chrome.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-chrome.zip)
- Firefox 109 və ya daha yeni üçün: [proxy-workbench-extension-firefox.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-firefox.zip)

Genişlənmə hələ brauzer mağazalarında yoxdur, ona görə onu əl ilə yükləyirsiniz. Python və ya başqa proqram lazım deyil. Yükləmə başlamırsa, eyni faylları [GitHub-dan](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension) götürün.

## Chrome, Edge, Brave və Opera-da quraşdırma

1. Arxivi yerində qalacaq bir qovluğa, məsələn, sənədlərinizə çıxarın. Brauzer genişlənməni oradan oxuyur, ona görə qovluğu silməyin və yerini dəyişməyin.
2. Genişlənmələr səhifəsini açın: `chrome://extensions`, `edge://extensions`, `brave://extensions` və ya `opera://extensions`.
3. **Developer mode** (Tərtibatçı rejimi) seçimini yandırın.
4. **Load unpacked** (Açılmış genişlənməni yüklə) klikləyin və `manifest.json` olan qovluğu seçin.
5. Proxy Workbench-i alətlər panelinə bərkidin.

Yeni versiya özü gəlmir. Arxivi yenidən yükləyin, faylları eyni qovluqda əvəz edin və genişlənmə kartındakı dairəvi oxa klikləyin.

### Digər masaüstü brauzerlər

| Brauzer | Sizə nə lazımdır |
| --- | --- |
| Edge | Chrome arxivi, `edge://extensions` ünvanında tərtibatçı rejimi. |
| Opera | Chrome arxivi, `opera://extensions`. Lazım olan saytlara girişi yoxlayın. Daxili VPN və ya proxy alətləri proxy idarəetməsini bloklaya bilər. |
| Brave | Chrome arxivi, `brave://extensions`. Proxy-ni hansı genişlənmənin idarə etdiyini yoxlayın. |
| Yandex Browser | Qovluq yükləmək mümkündürsə, `browser://extensions` ünvanında Chrome arxivini sınayın. |
| Vivaldi | Chrome arxivi, `vivaldi://extensions`. |
| Safari | Heç bir arxiv uyğun gəlmir. Safari şəbəkəni idarə etməyin fərqli yolu və Apple imzası olan ayrıca versiya tələb edir. |

Chrome əsaslı brauzerlər Manifest V3 və proxy-ni idarə etmək icazəsi tələb edir. Parolla giriş üçün Chrome 108 və ya `webRequestAuthProvider` dəstəkləyən uyğun brauzer lazımdır. Brauzer və administrator qorumaları buna mane olursa, onları olduğu kimi saxlayın.

## Firefox-da quraşdırma

1. Arxivi bir qovluğa çıxarın.
2. `about:debugging#/runtime/this-firefox` ünvanını açın.
3. **Load Temporary Add-on** (Müvəqqəti əlavə yüklə) klikləyin və həmin qovluqdan `manifest.json` faylını seçin.

Firefox bu yolla yüklənmiş əlavəni yalnız brauzeri bağlayana qədər saxlayır. Hər açılışdan sonra `manifest.json` faylını yenidən yükləyin. Genişlənmə mağazaya düşənə qədər bu belə qalacaq.

## Necə istifadə etməli

1. Genişlənmə işarəsinə klikləyin və mənbə seçin:
   - **Free checked** (Pulsuz yoxlanmış): bu layihə üçün GitHub Actions tərəfindən hər üç saatdan bir yoxlanan, ehtiyat güzgüləri olan HTTP və SOCKS5 proxy-lər.
   - **My proxy** (Öz proxy-m): host, port, istəyə bağlı istifadəçi adı və parol. İstifadəçi adı olan proxy üçün **Allow proxy login** (Proxy girişinə icazə ver) klikləyin.
   - **Gateway** (Şlüz): bu kompüterdə işləyən Proxy Workbench (defolt olaraq `127.0.0.1:8899`).
2. Pulsuz proxy-lər üçün **Country** (Ölkə) seçin (başlanğıcda **Fastest**, yəni ən sürətli) və **Connect** (Qoşulun) klikləyin.
3. İlk pulsuz proxy-dən əvvəl genişlənmə xəbərdarlıq göstərir. Onu oxuyun və **Got it, connect** (Aydındır, qoşul) klikləyin.
4. Genişlənmə namizədləri sıra ilə, hər birinə 6 s limitlə 12 ünvana qədər yoxlayır və irəliləyişi göstərir: **Checking proxy 3 of 12** (12 proxy-dən 3-ü yoxlanır).
5. Nişan **ON** göstərəndə saytınızı açın. Bitirdikdə **Disconnect** (Bağlantını kəsin) klikləyin.

## Proxy-dən hansı saytlar keçir

Defolt olaraq **All sites** (Bütün saytlar) seçilib. Localhost, özəl ünvanlar və **Bypass proxy** (Proxy-dən yan keç) bölməsindəki qeydlər birbaşa gedir. Domen qaydalarına alt domenlər də daxildir.

**Sayt, siyahı və ya tab seçdiyiniz zaman digər trafik bu proxy-nin qoruması olmadan birbaşa gedir.** Şəkillər və videolar başqa domenlərdən istifadə edə bilər. Bağlantı yoxlaması yenə proxy üzərindən aparılır. Chrome-da buraya `www.gstatic.com` ünvanına bütün HTTPS sorğuları daxildir, çünki brauzer səhifə yolunu gizlədir.

1. Adi veb səhifə açın və genişlənmə işarəsinə klikləyin. Göstərilən domeni bütün tablarda yönləndirmək üçün **Only this site** (Yalnız bu sayt) seçin. Chrome-da `activeTab` açılır pəncərəni açanda cari səhifə ünvanını oxumağa imkan verir.
2. Firefox-da **Only this tab** (Yalnız bu tab) həmin tabdakı keçidləri izləyir. Digər tablar və tab ID-si olmayan sorğular birbaşa gedir.
3. Seçiminizi yoxlayın, **Connect** (Qoşulun) klikləyin və səhifəni yeniləyin. Qoşulmazdan əvvəl ləğv etmək üçün seçimə yenidən klikləyin. **Disconnect** (Bağlantını kəsin) əvvəlki brauzer ayarlarını bərpa edir. Seçilmiş tabı bağlamaq da proxy-ni kəsir.
4. Saxlanılmış siyahı üçün **Settings → Listed sites only** (Ayarlar → Yalnız siyahıdakı saytlar) bölməsini açın. **Video**, **AI**, **Social media** və ya ayrı-ayrı xidmətləri seçin. Öz domenlərinizi hər sətirdə bir dənə olmaqla əlavə edin və **Save** (Saxlayın) klikləyin. Dəyişikliklər növbəti bağlantıda qüvvəyə minir. Normal vəziyyətə qayıtmaq üçün **All sites** (Bütün saytlar) seçin və istisnaları yoxlayın.

## Qaydaları SwitchyOmega və ya ZeroOmega-dan köçürmək

1. Köhnə genişlənmədə "Import/Export -> Make backup" seçin. Bu faylı gizli saxlayın.
2. Proxy Workbench-də **Settings → Import rules** (Ayarlar → Qaydaları idxal et) seçin və `.bak` faylını (schema 2 JSON) və ya UTF-8 ya da Base64 AutoProxy siyahısını göstərin. Limitlər: 1 MiB, 256 profil və mövcud siyahı daxil 4096 qayda.
3. Təklif olunan rejimi, proxy domenlərini və istisnaları yoxlayın. Ötürülən qeydlər sətir nömrələrini və ya `#2/3` kimi profil və qayda nömrələrini göstərir. `*.example.org`, `||example.org^` kimi sadə domenlər və `@@||example.org^` kimi istisnalar dəstəklənir. Müxtəlif profillərdəki domenlərin hamısı seçilmiş bir proxy-dən istifadə edir. Yollar, mürəkkəb şablonlar, serverlər, parollar, abunəliklər və skriptlər idxal olunmur.
4. **Add to list** (Siyahıya əlavə et) klikləyin, sahələri yoxlayın və **Save** (Saxlayın) klikləyin. Proxy domenləri əlavə etmək **Listed sites only** (Yalnız siyahıdakı saytlar) seçimini aktivləşdirir. Mövcud qeydlər yerində qalır. Ön baxışda **Cancel** (Ləğv et) hər şeyi dəyişməz saxlayır. Saxladıqdan sonra dəyişikliyi geri qaytarmaq üçün əlavə olunan sətirləri silin və köhnə rejimi bərpa edin.

## Workbench proxy-sini Omega-da istifadə edin

Əvvəlcə Omega-nın ehtiyat nüsxəsini çıxarın. Masaüstü tətbiqdə işləyən HTTP şlüzünün ünvanını və portunu yoxlayın. SwitchyOmega və ya ZeroOmega-da "Proxy" profili yaradın, HTTP, `127.0.0.1` və həmin portu daxil edin, dəyişiklikləri tətbiq edin və profili seçin. Proxy-ni yalnız bir genişlənmə idarə etməlidir.

ZeroOmega üçün "Gateway -> Developer tools -> ZeroOmega" altından [şlüz profilini yükləyə](../gateway/omega-profile.md#download-from-desktop) bilərsiniz. Mövcud ayarları saxlamağı seçin, dəyişiklikləri yoxlayın və yeni faylı "Import/Export -> Restore from file" ilə yükləyin. Bərpa etmək ayarları əvəz edir. Geri qayıtmaq üçün ilkin ehtiyat nüsxəsini bərpa edin və əvvəlki profili seçin.

## Chrome-da proxy parolları

**My proxy** (Öz proxy-m) altında HTTP seçin və host, port, istifadəçi adı və parol daxil edin. **Allow proxy login** (Proxy girişinə icazə ver) klikləyin. Bütün saytlara giriş icazəsi brauzerə istənilən ünvan üçün proxy giriş sorğularını ötürməyə imkan verir. Genişlənmə yalnız seçilmiş proxy hostu və portu üçün, hər sorğuya bir dəfə cavab verir. Rədd edilərsə məlumatlarınızı yoxlayın. Chrome bu giriş üsulunu SOCKS5 üçün dəstəkləmir.

Brauzer profili bu məlumatları saxlayır. Parolu masaüstü tətbiqdə saxlamaq üçün parol tələb etməyən yerli portla **Gateway** (Şlüz) istifadə edin. Həmin portu digər cihazlara bağlı saxlayın.

## Saytlar nəyi görə bilər

Brauzerin saat qurşağını və dillərini görmək üçün **What sites can see** (Saytlar nəyi görə bilər) bölməsini açın. Genişlənmə onları dəyişmir. **Check IP and WebRTC** (IP və WebRTC yoxla) `api64.ipify.org` ünvanına müraciət edir. Xidmət genişlənmə səhifəsinin sorğu IP-sini görür. Sayt, siyahı və ya tab rejimində bu sorğu birbaşa gedə bilər, ona görə seçilmiş səhifə fərqli ünvan göstərə bilər.

WebRTC yoxlaması xarici server olmadan yerli ünvanları axtarır. Brauzer `.local` adı göstərə və ya ünvanları gizlədə bilər. Boş nəticə qorumaya zəmanət vermir. **Limit WebRTC while connected** (Qoşulu olarkən WebRTC-ni məhdudlaşdır) bütün tablar üçün brauzer ayarını idarə edir. Genişlənmənin məhdudiyyətini qaldırmaq üçün işarəni götürün.

## Bilməli olduğunuz məqamlar

- **Yalnız bu brauzer.** Bütün kompüteri dəyişmir və sistem VPN-i deyil. Digər proqramlar birbaşa gedir.
- **Tanımadığınız şəxslərin serverləri.** Pulsuz proxy-lər yad adamlara məxsusdur. Sahibi hansı saytları açdığınızı görür. Onlarla parol daxil etməyin və bankınızı açmayın.
- **Yalnız HTTPS.** Pulsuz proxy-dən yalnız `https://` və `wss://` keçir. Seçilmiş saytlarda adi `http://` səhifələri bloklanır.
- **WebRTC.** İşarə qoyulduqda, brauzer icazə verirsə, genişlənmə `webRTCIPHandlingPolicy` ayarını `disable_non_proxied_udp` olaraq təyin edir. Brauzer siyasəti bu ayarı bloklayırsa, WebRTC yenə əsl ünvanınızı göstərə bilər.
- **Ölkə etiketləri.** Adi `proxies.txt` faylında hər sətirdə ölkə etiketi yoxdur. Metaməlumatlarda yalnız ölkə üzrə saylar verildikdə genişlənmə bunu açıq şəkildə bildirir.
- **Yerli saxlanma.** Ayarlar və qaydalar brauzerdə qalır. Siyahılar və yoxlamalar xarici xidmətlərdən istifadə edir.

## İşləmirsə

- **Tərtibatçı rejimini yandırmaq olmur.** Bu kompüteri idarə edən şəxs bunu qadağan edib və genişlənmə buraya yüklənə bilməz.
- **İşləyən proxy tapılmadı.** Genişlənmə 12-yə qədər ünvan sınadı və proxy-ni söndürdü. Başqa ölkə seçin, **Refresh list** (Siyahını yenilə) klikləyin və ya sonra yenidən cəhd edin.
- **Proxy siyahısını GitHub və ya güzgülərindən yükləmək olmadı.** Bu şəbəkə GitHub və onun güzgülərini bloklayır. **My proxy** (Öz proxy-m) və ya **Gateway** (Şlüz) istifadə edin.
- **İstifadə zamanı proxy dayandı.** Pulsuz proxy-lər üçün genişlənmə növbəti namizədi sınayır və nişanı yeniləyir (axtararkən `...`, qoşulanda `ON`, xəta olanda `X`). Öz proxy-niz və yerli şlüz heç vaxt tanımadığınız şəxsin serverinə keçmir.
- **Bankınız və ya yerli sayt açılmır.** Onun domenini **Bypass proxy** (Proxy-dən yan keç) bölməsinə əlavə edib **Save** (Saxlayın) klikləyin.
- **Parollu öz proxy-niz işləmir.** İstifadəçi adı və parolu yoxlayın və **Allow proxy login** (Proxy girişinə icazə ver) klikləyin.
- **Bütün kompüter üçün VPN lazımdır.** Masaüstü Proxy Workbench tətbiqindən istifadə edin: [Bloklanmış saytları bir düymə ilə açın](connect.az.md).

## Özünüz yığın

Arxivlər [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser) qovluğundan hazırlanır. Özünüz yığmaq istəyirsinizsə, mənbə kodunu götürün və Python 3.11 ya da daha yeni versiya ilə bu əmri icra edin. Arxivdə yeni düymələr yoxdursa, cari mənbələrdən yığın.

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
