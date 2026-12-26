---
layout: guide
lang: az
title: "VPN vasitəsilə Nintendo Switch və Switch 2"
description: "Switch şəbəkə ayarlarında Android telefondan və ya kompüterdən ünvan və portu daxil edin."
entrance: open
order: 18
---

# VPN vasitəsilə Nintendo Switch və Switch 2

[English](nintendo-switch.md)

Nintendo Switch və ya Switch 2-yə VPN tətbiqi quraşdırmaq olmur, lakin şəbəkə ayarlarında əl ilə proksi var. Proksi konsolun veb trafikini VPN-dən keçirən telefonunuzun və ya kompüterinizin ünvanıdır.

**Nə lazımdır:** Nintendo Switch və ya Switch 2 və eyni ev Wi-Fi şəbəkəsində və ya telefonun giriş nöqtəsində olan (yaxud eyni yönləndiriciyə kabellə qoşulmuş) Android telefon və ya kompüter. Qonaq Wi-Fi cihazları bir-birindən ayırır və işləməyəcək.

**Lazım olan düymə: VPN-i paylaş** (Android)

## Android telefondan

1. Telefonda **Workbench VPN** tətbiqini bir server vasitəsilə qoşun. Birbaşa yan keçid rejimi paylaşa bilmir. Tətbiqin quraşdırılması: [Android](phone-android.az.md).
2. Əsas səhifədə **VPN-i televizorla paylaş** düyməsinə toxunun (və ya **Daha çox → VPN-i paylaş** açın) və **Paylaşımı yandırın** düyməsinə toxunun. Bu səhifəni açıq saxlayın: **Ünvan** və **Port** addımların düz altındadır (port adətən `8899` olur).
3. Switch və ya Switch 2-ni eyni Wi-Fi şəbəkəsinə, telefonun giriş nöqtəsinə və ya LAN kabeli ilə eyni yönləndiriciyə qoşun.
4. Proksi ayarlarını açın ([Nintendo təlimatı](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22411)): HOME Menu → System Settings → Internet → Internet Settings. Wi-Fi üçün Registered Networks altında şəbəkənizi seçin; dok-stansiya vasitəsilə LAN-lı Switch 2-də Saved Networks altında Wired Connection seçin. Change Settings → Proxy Settings → On seçin.
5. Server sahəsinə telefonun ünvanını, Port sahəsinə isə portu yazın. Auto-Authentication bəndini Off saxlayın (login və parolu boş buraxın). Save, sonra **OK** seçin.
6. Şəbəkəyə qoşulun və ya Test Connection başladın. Telefon cihazın sizə aid olub-olmadığını soruşur: **Bəli, icazə verin** düyməsinə toxunun. Konsolda Test Connection-u yenidən başladın.

**İşlədiyini necə görməli:** Test Connection uğurlu olur, konsolun ünvanı telefonda **İcazə verilən cihazlar** altında görünür və Nintendo eShop və ya video VPN ölkəsində açılır.

## Kompüterdən

1. Kompüterdə Proxy Workbench-i açın və soldan **Internet** (İnternet) seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **Connect** (Qoşulun) basın.
2. **All ways and settings** (Bütün üsullar və ayarlar) **→ Connect a phone, a TV, a console or a router** (Telefon, televizor, konsol və ya yönləndirici qoşun), sonra **TV and console** (Televizor və konsol), **Console, or a TV with a proxy setting** (Proksi ayarı olan konsol və ya televizor) və **Show the address and the port** (Ünvanı və portu göstərin) basın. **Address** (Ünvan) və **Port** (Port) həmin səhifədə görünür (adətən port `8888`, `8080` və ya `3128` olur). Parolsuz ictimai Wi-Fi-də həmin şəbəkəni tanımadığınız şəxslər paylaşdığı üçün tətbiq əvvəlcə soruşur.
3. Həmin ünvanı və portu Switch və ya Switch 2-də Proxy Settings altında daxil edin, Auto-Authentication bəndini Off saxlayın və Save, sonra **OK** seçin.
4. Konsolda Test Connection başladın. Kompüterdə **Yes, allow** (Bəli, icazə verin) basın, sonra Test Connection-u təkrarlayın.

**İşlədiyini necə görməli:** kompüter konsolun ünvanının yanında **It works through this computer.** (Bu kompüter vasitəsilə işləyir.) göstərir və Test Connection keçir.

## Nə keçir və necə geri qaytarmaq olar

- Nintendo eShop, yeniləmələr, yükləmələr və video VPN-dən keçir (yalnız TCP).
- Onlayn oyun əsasən UDP istifadə edir və proksidən yan keçir. Onlayn oyun üçün [öz serveriniz](i-have-a-key.az.md) olan yönləndirici lazımdır. [Televizor, konsol və ya yönləndirici](tv-console-router.az.md) təlimatına baxın.
- Android telefonda təsdiq yalnız bu sessiya üçün qüvvədədir. VPN və ya Wi-Fi kəsilərsə, paylaşım avtomatik dayanır. Bitirmək üçün cihazın yanındakı **Bağlantını kəsin** və ya **Paylaşımı söndürün** düyməsinə toxunun.
- Kompüterdə giriş yenidən başladıqdan sonra da eyni ev şəbəkəsində saxlanılır (eyni anda 8-dək cihaz). Bitirmək üçün cihazın yanındakı **Remove** (Sil) və ya **Turn off for all** (Hamı üçün söndür) istifadə edin.
- Paylaşım dayandıqda və ya kompüter sönülü olanda konsolda internet olmur. Proxy Settings bəndini yenidən Off edin və Save seçin.

## İşləmədisə

- **Telefon və ya kompüter soruşmur.** Konsol qonaq Wi-Fi-də deyil, eyni ev şəbəkəsində olmalıdır. Kompüterin təhlükəsizlik divarı soruşarsa, daxil olan bağlantılara icazə verin.
- **İşləyirdi və dayandı.** Yönləndirici telefona və ya kompüterə yeni ünvan vermiş ola bilər, yaxud telefon paylaşımı dayanıb. Ekrana yenidən baxın və cari ünvanla portu daxil edin.
- **eShop açılır, onlayn oyun açılmır.** UDP üzərindən oyun trafiki proksidən yan keçir. Onlayn oyun üçün öz serveriniz olan yönləndirici lazımdır.
- **Paylaşımı söndürdükdən sonra internet yoxdur.** Switch və ya Switch 2-də Proxy Settings bəndini yenidən Off edib saxlayın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
