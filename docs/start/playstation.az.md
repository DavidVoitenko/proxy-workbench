---
layout: guide
lang: az
title: "PlayStation: PS5 və PS4 VPN üzərindən"
description: "Android telefon və ya kompüterin ünvan və portunu PlayStation şəbəkə ayarlarına yazın."
entrance: open
order: 17
---

# PlayStation: PS5 və PS4 VPN üzərindən

[English](playstation.md)

PlayStation-a VPN tətbiqi quraşdırmaq olmur, amma proxy təyin etmək olar ([Sony təlimatı](https://www.playstation.com/en-us/support/connectivity/internet-connect-playstation/)). PlayStation yalnız IPv6 olan şəbəkələri dəstəkləmir.

**Sizə nə lazımdır:** PS5 və ya PS4, həmçinin eyni ev şəbəkəsində (qonaq Wi-Fi deyil) Android telefon və ya kompüter.

**Lazım olan düymə: VPN-i paylaş** (Android)

## Android telefondan

1. Telefonda **Workbench VPN**-i bir server üzərindən qoşun (birbaşa keçid rejimində paylaşmaq olmur; [quraşdırma təlimatı](phone-android.az.md)).
2. **Daha çox → VPN-i paylaş** bölməsini açın və **Paylaşımı yandırın** düyməsinə toxunun. **Ünvan** və **Port** görünür (adətən `8899`).
3. PlayStation-u eyni Wi-Fi-ya, telefonun giriş nöqtəsinə və ya LAN kabeli ilə ev yönləndiricisinə qoşun.
4. Proxy sahələrini açın:
   - PS5: Settings → Network → Settings → Set Up Internet Connection. Şəbəkənizi seçin, pultda Options düyməsinə basın, Advanced Settings, sonra Proxy Server seçin.
   - PS4: Settings → Network → Set Up Internet Connection → Custom (Proxy Server görünənədək IP, DHCP, DNS və MTU ayarlarını Automatic saxlayın).
5. Proxy Server seçimini Use edin və sahələri dəqiq doldurun: Address (telefondakı və ya kompüterdəki **Ünvan** sətrindən) və Port Number (**Port** sətrindən). Giriş adı və parol sahəsi yoxdur. Done seçin.
6. Test Internet Connection işə salın. Telefonda **Bəli, icazə verin** düyməsinə toxunun, sonra PlayStation-da yoxlamanı təkrarlayın.

**İşlədiyini necə bilməli:** yoxlama uğurla keçir, konsol **İcazə verilən cihazlar** altında görünür və mağaza VPN ölkəsində açılır.

## Kompüterdən

1. Kompüterdə Proxy Workbench-i açın və soldan **İnternet** bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **Qoşul** düyməsinə basın.
2. **Bütün üsullar və ayarlar** → **Telefon, televizor, konsol və ya yönləndirici qoş**, sonra **Televizor və konsol**, **Konsol və ya proxy ayarı olan televizor** və **Ünvanı və portu göstər** düymələrinə basın. **Ünvan** və **Port** həmin səhifədə görünür (adətən port `8888`, `8080` və ya `3128`). Parolsuz ictimai Wi-Fi şəbəkəsində tətbiq əvvəlcə soruşur, çünki bu şəbəkədən kənar şəxslər də istifadə edir.
3. Həmin ünvanı və portu PS5 və ya PS4-də eyni Proxy Server menyusuna yazın və Use seçin.
4. PlayStation-da Test Internet Connection işə salın. Kompüterdə **Bəli, icazə ver** düyməsinə basın, sonra konsolda Test Internet Connection yoxlamasını təkrarlayın.

**İşlədiyini necə bilməli:** kompüterdə konsolun ünvanının yanında **Bu kompüter vasitəsilə işləyir.** yazısı görünür və PlayStation yoxlaması uğurla keçir.

## Nə keçir və necə geri qayıtmalı

- PlayStation Store, video tətbiqləri və oyun yükləmələri VPN-dən keçir (yalnız TCP).
- Onlayn oyunlar əsasən UDP istifadə edir və proxy-dən yan keçir. Onlayn oyunlar üçün yönləndiricidə [öz serveriniz](i-have-a-key.az.md) və ya öz serveriniz olan kabelli Linux kompüterində [bütün ev üçün VPN](home-gateway.az.md) lazımdır (pulsuz serverlər mağaza, video və yükləmələr üçündür, dostlarla onlayn oyun üçün deyil). Baxın: [televizor, konsol və ya yönləndirici](tv-console-router.az.md).
- Android telefonda icazə yalnız bu sessiya üçün qüvvədədir. VPN və ya Wi-Fi kəsilərsə, paylaşım avtomatik dayanır. Dayandırmaq üçün cihazın yanındakı **Bağlantını kəsin** və ya **Paylaşımı söndürün** düyməsinə toxunun.
- Kompüterdə giriş yenidən başladıqdan sonra da eyni ev şəbəkəsində yadda saxlanır (eyni vaxtda 8 cihazadək). Dayandırmaq üçün cihazın yanındakı **Sil** və ya **Hamısı üçün söndür** düyməsindən istifadə edin.
- Paylaşım dayandıqda və ya kompüter söndürüldükdə PlayStation-da internet olmur. Eyni Proxy Server menyusunu açın və onu yenidən Do Not Use edin.

## İşləmədisə

- **Telefon və ya kompüter soruşmur.** Konsol qonaq Wi-Fi-da deyil, eyni ev şəbəkəsində olmalıdır. Kompüterin təhlükəsizlik divarı soruşarsa, daxil olan bağlantılara icazə verin.
- **İşləyirdi və dayandı.** Yönləndirici telefona və ya kompüterə yeni ünvan vermiş ola bilər, yaxud telefondakı paylaşım dayanmışdır. Ekrana yenidən baxın və konsola cari ünvan və portu yazın.
- **Mağaza açılır, onlayn oyun yox.** UDP üzərindən oyun trafiki proxy-dən yan keçir. Onlayn oyun üçün öz serveriniz olan yönləndirici lazımdır.
- **Paylaşımı söndürdükdən sonra internet yoxdur.** PlayStation-da Proxy Server seçimini yenidən Do Not Use edin.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
