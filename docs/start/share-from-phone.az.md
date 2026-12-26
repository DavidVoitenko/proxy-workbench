---
layout: guide
lang: az
title: "Telefondakı VPN-i başqa telefona və ya kompüterə paylaşın"
description: "Android VPN-ni USB kabeli və ya proksi ilə ikinci telefona və kompüterə ötürün, həmçinin iPhone üçün işləyən üç üsul."
entrance: open
order: 2.25
---

# Telefondakı VPN-i başqa telefona və ya kompüterə paylaşın

[English](share-from-phone.md)

Telefonunuzda VPN işləyir və onu ikinci telefona və ya kompüterə paylaşmaq istəyirsiniz, ya da iPhone-dan paylaşmağa çalışdınız və alınmadı.

**VPN-i paylaş** (Android-də)

## Android-dən ikinci telefona

1. Birinci Android telefonda Workbench VPN-i server vasitəsilə qoşun. Serversiz birbaşa keçid rejimində paylaşmaq olmur.
2. Telefonun giriş nöqtəsini yandırın və ya hər iki telefonu eyni Wi-Fi şəbəkəsinə qoşun (qonaq Wi-Fi olmasın).
3. **Daha çox → VPN-i paylaş** bölməsini açın və **Paylaşımı yandırın** düyməsinə toxunun. QR kod, **Ünvan** və **Port** (adətən `8899`) görünəcək.
4. İkinci telefonda QR kodu skan edin:
   - Workbench VPN olan Android: **Bu telefon vasitəsilə qoşulun** düyməsinə toxunun. Server UDP dəstəkləyirsə, zənglər və oyunlar da daxil olmaqla bütün tətbiqlər birinci telefondan keçir.
   - iPhone: quraşdırma səhifəsini açın, `/proxy.pac` ünvanını kopyalayın, sonra Settings → Wi-Fi → i → Configure Proxy → Automatic bölməsinə keçib URL sahəsinə yapışdırın (yaxud **Ünvan** və **Port** dəyərlərini əl ilə daxil edin).
   - Tətbiqsiz Android: bu Wi-Fi şəbəkəsinin ayarlarını açın, əl ilə proksi seçin və **Ünvan** və **Port** dəyərlərini daxil edin.
5. İkinci telefon proksi vasitəsilə sayt açanda birinci Android telefonda **Bəli, icazə verin** düyməsinə toxunun.

## Android-dən kompüterə USB kabeli və ya proksi ilə

Adi [Android giriş nöqtəsi və USB modem](https://support.google.com/android/answer/9059108) VPN tətbiqlərindən ([VpnService](https://developer.android.com/reference/android/net/VpnService)) yan keçir. Bunun əvəzinə **VPN-i paylaş** funksiyasından istifadə edin:

1. Android telefonda Workbench VPN-i server vasitəsilə qoşun.
2. USB kabeli üçün (Windows, Linux və ya USB Ethernet dəstəklənən macOS) əvvəlcə məlumat ötürən kabeli qoşun və Android şəbəkə ayarlarında USB modemi yandırın. Simsiz istifadə üçün giriş nöqtəsini yandırın və ya eyni Wi-Fi şəbəkəsinə qoşulun.
3. **Daha çox → VPN-i paylaş** bölməsini açın və **Paylaşımı yandırın** düyməsinə toxunun. Tətbiq yerli **Ünvan**, **Port** (adətən `8899`) və `/proxy.pac` keçidini göstərir.
4. Kompüterdə həmin `/proxy.pac` ünvanını və ya əl ilə HTTP/HTTPS **Ünvan** və **Port** dəyərlərini qurun (istifadəçi adı və parol boş qalsın): Windows (Ayarlar → Şəbəkə və internet → Proksi), macOS (System Settings → Network → Details → Proxies), Linux şəbəkə ayarları və ya ayrıca bir proqram.
5. Kompüterdə istənilən saytı açın və Android telefonda **Bəli, icazə verin** düyməsinə toxunun.

Yalnız proksidən istifadə edən proqramlar TCP trafikini telefon üzərindən göndərir. UDP istifadə edən oyunlar və proksini nəzərə almayan tətbiqlər ünvanınızı göstərə bilər. Bitirdikdə əvvəlki proksi ayarını geri qaytarın. Paylaşım dayansa, VPN qayıdanda telefon onu bərpa etməyə çalışır. Yeni giriş nöqtəsi ünvanı yenidən icazə tələb edə bilər.

## iPhone-unuz varsa üç üsul

iOS-dakı [Personal Hotspot](https://support.apple.com/en-us/111785) mobil interneti birbaşa paylaşır və kənar VPN tətbiqlərini digər cihazlara ötürmür. Bunun əvəzinə bu üç üsuldan birini seçin:

1. iPhone-da Personal Hotspot-u yalnız internet üçün yandırın və [kompüterdə Proxy Workbench](connect.az.md) və ya [Android-də Workbench VPN](phone-android.az.md) işlədin.
2. Eyni Wi-Fi şəbəkəsində [kompüterdə Proxy Workbench](phone-iphone.az.md) işlədin və VPN-i iPhone-a və digər cihazlara paylaşın (yaxud [Linux-da ev şlüzündən](home-gateway.az.md) istifadə edin).
3. [Yönləndiricidə](home-router.az.md) [öz serverinizə](i-have-a-key.az.md) bağlantı qurun və hər cihazda bağlantını yoxlayın.

## Alınmadısa

- Android telefon icazə soruşmur. **Paylaşımı yandırın** düyməsinə toxunmazdan əvvəl USB modemi və ya giriş nöqtəsini yandırın, cihazları bir-birindən ayıran qonaq Wi-Fi şəbəkələrindən uzaq durun.
- Dayandırdıqdan sonra internet yoxdur. İkinci telefonda və ya kompüterdə proksini yenidən söndürün.
- Məxfilik qeydi. Tanımadığınız şəxslərin pulsuz serverləri üzərindən parol daxil etməyin və bank açmayın ([Nə qədər təhlükəsizdir?](is-it-safe.az.md)).

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
