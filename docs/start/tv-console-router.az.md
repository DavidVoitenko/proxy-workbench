---
layout: guide
lang: az
title: "Televizor, konsol və ya yönləndirici"
description: "VPN-i televizora, PlayStation, Switch, Xbox, Apple TV və ya bütün evə qoşun."
entrance: open
order: 16
---

# Televizor, konsol və ya yönləndirici

[English](tv-console-router.md)

Konsola və ya televizora VPN-i həmişə quraşdırmaq olmur. Proxy telefonunuzun və ya kompüterinizin veb-trafiki VPN-dən keçirən ünvanıdır. Kompüteriniz, Android telefonunuz və ya yönləndiriciniz kömək edə bilər. Cihazınızı tapın.

| Cihaz | Nə kömək edir | Kompüter açıq qalmalıdır? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.az.md), [Nintendo Switch və Switch 2](nintendo-switch.az.md), proxy ayarı olan televizor | Android telefondan və ya kompüterdən ünvan və port | Bəli (və ya telefon) |
| [10-dan köhnə Android telefon](#old-phone) | Kompüterdən ünvan və port | Bəli |
| [Android TV, Google TV, TV pristavkalar, Fire TV](android-tv.az.md) | Birbaşa televizordakı tətbiqimiz | Xeyr |
| [Xbox (Series X, Series S, One)](xbox.az.md) | Windows giriş nöqtəsi, Windows-dan Ethernet kabeli, yönləndirici və ya [kabelli Linux şlüzü](home-gateway.az.md) | Bəli, ya da yönləndirici / Linux |
| [Apple TV (tvOS)](apple-tv.az.md) | Pulsuz App Store tətbiqi (tvOS 17+), [kabelli Linux şlüzü](home-gateway.az.md), yönləndirici, AirPlay ekran əks etdirməsi və ya HDMI | Xeyr (tətbiq/yönləndirici) / Linux |
| [Android olmayan televizorlar (Samsung, LG)](tv-samsung-lg.az.md) | HDMI kabeli, bütün ekranın əks etdirilməsi, yönləndirici və ya [kabelli Linux şlüzü](home-gateway.az.md) (proxy yalnız nadir modellərdə olur) | Bəli, ya da yönləndirici / Linux |
| Evdəki hər şey | Yönləndirici və öz serveriniz, yaxud [kabelli Linux şlüzü](home-gateway.az.md) | Xeyr (yönləndirici) / Linux |

Cihazlara görə qısa təlimatlar: [PlayStation](playstation.az.md) · [Nintendo Switch](nintendo-switch.az.md) · [Xbox](xbox.az.md) · [Apple TV](apple-tv.az.md) · [Android TV, Fire TV, Apple TV, Samsung və LG](android-tv.az.md) · [Bütün ev üçün VPN](home-gateway.az.md) · [Televizoruma hansı üsul uyğundur](tv-brands.az.md) · [Fire TV Stick](fire-tv.az.md) · [Samsung və LG](tv-samsung-lg.az.md).

## PlayStation, Nintendo Switch, proxy ayarı olan televizor (kompüterdən)

1. Proxy Workbench-i açın və soldan **Internet** (İnternet) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **Connect** (Qoşulun) düyməsinə basın.
2. **All ways and settings → Connect a phone, a TV, a console or a router** (Bütün üsullar və ayarlar → Telefon, televizor, konsol və ya yönləndirici qoş), sonra **TV and console** (Televizor və konsol) və **Console, or a TV with a proxy setting** (Konsol və ya proxy ayarı olan televizor) seçin.
3. **Show the address and the port** (Ünvanı və portu göstər) düyməsinə basın. Həmin səhifədə **Address** (Ünvan) və **Port** görünür (adətən `8888`, `8080` və ya `3128` portu). Parolsuz ictimai Wi-Fi-də tətbiq əvvəlcə soruşur, çünki həmin şəbəkəni tanımadığınız şəxslər də istifadə edir.
4. Konsolda və ya televizorda şəbəkə ayarlarını açın, ev şəbəkənizi seçin, proxy serverini yandırın və bu ünvanla portu yazın. İstifadəçi adı və parol xanalarını boş saxlayın.
5. Konsolda internet yoxlamasını başladın. İlk dəfə alınmaya bilər. Kompüter cihazın sizə aid olub-olmadığını soruşur: **Yes, allow** (Bəli, icazə ver) düyməsinə basın.
6. Konsolda yoxlamanı bir də başladın.

Kompüter cihazın yanında **It works through this computer.** (Bu kompüter vasitəsilə işləyir.) göstərir. Eyni anda 8 cihaz istifadə edə bilər və yenidən başladıqdan sonra da eyni ev şəbəkəsində icazə saxlanılır. Dayandırmaq üçün cihazın yanındakı **Remove** (Sil) və ya **Turn off for all** (Hamısı üçün söndür) düyməsini istifadə edin. Cihazlar yalnız internetə çıxır, kompüterin özünə və ya ev şəbəkənizin qalan hissəsinə daxil ola bilmir.

Mağaza, video və yükləmələr bundan sonra kompüterdən keçir. Onlayn oyunlar çox vaxt proxy-dən yan keçir: bunun üçün yönləndirici lazımdır. Kompüter sönülü olanda konsolda da proxy-ni söndürün, yoxsa onda internet olmayacaq.

<a id="old-phone"></a>

## 10-dan köhnə Android telefon

1. **Address** (Ünvan) və **Port** almaq üçün yuxarıdakı 1-dən 3-dək addımları kompüterdə yerinə yetirin.
2. Telefonda **Settings → Wi-Fi** (və ya **Network & internet → Wi-Fi**) bölməsini açın. Ev Wi-Fi şəbəkəsinə basıb saxlayın və ya onun ayarlar nişanına toxunun, sonra **Modify network** seçin.
3. **Advanced options** bölməsini açın, **Proxy** seçimini **Manual** edin, kompüterdəki **Ünvan** və **Port** dəyərlərini daxil edin və **Save** düyməsinə toxunun.
4. Telefonun brauzerində hər hansı səhifəni açın. İlk dəfə alınmaya bilər. Kompüterdə **Yes, allow** (Bəli, icazə ver) düyməsinə basın, sonra telefonda səhifəni yeniləyin.

Bəzi tətbiqlər Wi-Fi proxy-sini nəzərə almır və kompüterdən yan keçir. Kompüter sönəndə və ya evdən çıxanda həmin Wi-Fi ayarlarında **Proxy** seçimini yenidən **None** edin, yoxsa telefonda bu şəbəkədə internet olmayacaq.

## Android telefondan

Android TV, Google TV və ya TV pristavkada Workbench VPN-i birbaşa televizora quraşdırın. PlayStation, Switch, proxy menyusu olan başqa televizor, yaxud eyni Wi-Fi və ya telefonun giriş nöqtəsindəki planşet üçün telefon öz VPN-ini paylaşa bilər ([adi giriş nöqtəsinin VPN-dən niyə yan keçdiyi](android-hotspot-vpn.az.md)):

1. Telefonda Workbench VPN-i bir server vasitəsilə qoşun. Birbaşa yan keçmə rejimi paylaşa bilmir.
2. Əsas səhifədə **VPN-i televizorla paylaş** düyməsinə toxunun (və ya **Daha çox → VPN-i paylaş** bölməsini açın) və **Paylaşımı yandırın** düyməsinə toxunun. Səhifədə **Ünvan** və **Port** görünür (adətən `8899` portu).
3. Televizor, konsol və ya planşetdə şəbəkə ayarlarını açın, eyni Wi-Fi və ya giriş nöqtəsinə qoşulun, əl ilə proxy seçin və həmin ünvanla portu daxil edin. İstifadəçi adı və parol xanalarını boş saxlayın.
4. Cihaz qoşulanda telefon onun sizə aid olub-olmadığını soruşur. **Bəli, icazə verin** düyməsinə toxunun. Cihaz **İcazə verilən cihazlar** altında görünür və yalnız bu sessiya üçün icazəli qalır.

Televizor və ya konsolda proxy ayarı ilə mağaza, video və yükləmələr telefondan keçir (yalnız TCP), onlayn oyunlar və cihaz proxy-sini nəzərə almayan tətbiqlər isə yan keçir. VPN və ya Wi-Fi kəsiləndə paylaşım avtomatik dayanır; istənilən vaxt icazə verilən cihazın yanındakı **Bağlantını kəsin** və ya **Paylaşımı söndürün** düyməsinə toxuna bilərsiniz. Sonra televizorda və ya konsolda proxy-ni söndürün ki, yenidən interneti olsun.

## QR kodla VPN-i istənilən cihazla paylaşın

1. Server vasitəsilə işlək VPN bağlantısı olan Android telefonda **VPN-i paylaş** bölməsini açın və paylaşımı yandırın. Telefon QR kodu, yerli ünvanı və portu göstərir.
2. Digər cihazda eyni Wi-Fi və ya telefonun giriş nöqtəsinə qoşulun.
3. Telefon və ya planşetdə kameranı QR koda tutun. Bu cihaz üçün addımlar və ünvanla portu kopyalayan düymələri olan səhifə açılır. Kompüter, televizor və ya konsolda kamera yoxdur: telefonun ekranındakı ünvanı və portu yazın.
   - **iPhone və iPad:** səhifədə göstərilən `/proxy.pac` ünvanı ilə **Settings → Wi-Fi → i → Configure Proxy → Automatic** addımlarını izləyin və ya əl ilə proxy quraşdırın.
   - **Başqa Android telefon:** lazımdırsa Workbench VPN-i birbaşa birinci telefondan yükləyin, sonra bu telefonu server kimi əlavə edib qoşulmaq üçün **Bu telefon vasitəsilə qoşulun** düyməsinə toxunun. Birinci telefonun cari serveri UDP ötürürsə, zənglər və onlayn oyunlar da onun vasitəsilə işləyir. Əl ilə Wi-Fi proxy addımları da göstərilir.
   - **Windows, macOS və Linux:** sistem proxy ayarlarında avtomatik quraşdırma skriptinin ünvanını (`/proxy.pac`) istifadə edin və ya əl ilə proxy quraşdırın.
   - **ChromeOS, televizor və konsol brauzerləri:** ünvanı və portu əl ilə daxil edin, istifadəçi adı və parol xanalarını boş saxlayın.
4. Digər cihaz proxy-dən həqiqətən istifadə edəndə birinci telefon cihazın sizə aid olub-olmadığını soruşur. Quraşdırma səhifəsini və ya `/proxy.pac` faylını açmaq bu sualı yaratmır. Bu sessiya üçün bir dəfə **Bəli, icazə verin** düyməsinə toxunun.

`/proxy.pac` faylı ictimai saytları birbaşa bağlantıya qayıtmadan telefondan keçirir və yalnız ev şəbəkəsi ünvanlarını birbaşa saxlayır. Proxy vasitəsilə brauzerlər, video və yükləmələr telefondan keçir, əksər onlayn oyunlar və bəzi tətbiqlər isə proxy-ni nəzərə almayıb yan keçir. Workbench VPN quraşdırılmış başqa Android telefon bütün tətbiqləri, server UDP dəstəklədikdə isə UDP zənglərini və oyunları da birinci telefondan keçirir. Paylaşım bitəndə digər cihazda proxy-ni söndürün ki, yenidən interneti olsun.

## Apple TV, Samsung, LG və ya Xbox

- **Xbox (Series X|S, One):** proxy ayarı yoxdur. **Entire computer** (Bütün kompüter) aktiv olan Windows mobil giriş nöqtəsindən, Windows internet bağlantısını paylaşan Ethernet kabelindən və ya yönləndiricidən istifadə edin. Bax: [Xbox](xbox.az.md).
- **Apple TV (tvOS):** adi modellərdə Wi-Fi ayarlarında əl ilə proxy menyusu yoxdur (yalnız MDM vasitəsilə konfiqurasiya profilləri). Pulsuz App Store tətbiqləri (tvOS 17+), Linux ev şlüzü, AirPlay ekran əks etdirməsi, HDMI və ya yönləndirici üçün bax: [VPN ilə Apple TV](apple-tv.az.md).
- **Samsung (Tizen) və LG (webOS):** adi modellərdə adətən proxy menyusu olmur (yalnız IP və DNS). Kompüteri HDMI kabeli ilə qoşun və bütün ekranı əks etdirin.
- Video pleyerin içindəki yayım (cast) və ya AirPlay düyməsi kömək etmir: televizor videonu VPN-dən yan keçərək özü yükləyir. Bunun əvəzinə bütün ekranı əks etdirin (bəzi ödənişli xidmətlər ekran əks etdirməsini qadağan edir).

## Təcrübəli istifadəçilər üçün: yönləndirici

Yönləndirici üçün [öz serveriniz](i-have-a-key.az.md) lazımdır. Pulsuz serverlər tez-tez dayanır, onda bütün ev internetsiz qalardı. **All ways and settings → Connect a phone, a TV, a console or a router → Router** (Bütün üsullar və ayarlar → Telefon, televizor, konsol və ya yönləndirici qoş → Yönləndirici) bölməsində tətbiq WireGuard və ya OpenClash üçün yönləndirici faylı yaradır və nə etməli olduğunuzu göstərir.

## İşləmirsə

- **Telefon və ya kompüter soruşmur.** Konsol eyni ev şəbəkəsində olmalıdır. Qonaq şəbəkəsi cihazları bir-birindən ayırır. Kompüterin təhlükəsizlik divarı daxil olan bağlantılar barədə soruşarsa, icazə verin.
- **İşləyirdi və dayandı.** Yönləndirici kompüterə və ya telefona başqa ünvan vermiş ola bilər, yaxud telefon paylaşımı dayanıb. Səhifə cari ünvanı göstərir: onu konsolda yenidən yazın.
- **Dayandırdıqdan sonra internet yoxdur.** Konsolun və ya televizorun şəbəkə ayarlarında proxy-ni söndürün.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
