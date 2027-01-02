---
layout: guide
lang: tr
title: "Telefon VPN’ini başka bir telefon veya bilgisayarla paylaşın"
description: "Bir Android VPN’ini ikinci bir telefona, USB kablosuyla veya proxy olarak aktarın; ayrıca iPhone ile çalışan üç yol."
entrance: open
order: 2.25
---

# Telefon VPN’ini başka bir telefon veya bilgisayarla paylaşın

[English](share-from-phone.md)

Telefonunuzda çalışan bir VPN var ve bunu ikinci bir telefonla veya bilgisayarla paylaşmak istiyorsunuz, ya da iPhone’dan paylaşmayı denediniz ve işe yaramadı.

**VPN’i paylaş** (Android’de)

## Android’den ikinci bir telefona

1. İlk Android telefonda Workbench VPN’i bir sunucu üzerinden bağlayın. Sunucusuz mod paylaşım yapamaz.
2. Telefonun erişim noktasını açın veya her iki telefonu aynı Wi-Fi ağına bağlayın (misafir Wi-Fi değil).
3. **Daha fazla → VPN’i paylaş** yolunu açın ve **Paylaşımı aç** düğmesine dokunun. Bir QR kod, **Adres** ve **Bağlantı noktası** (genellikle `8899`) görünür.
4. İkinci telefonda QR kodu tarayın:
   - Workbench VPN kurulu Android: **Bunun üzerinden bağlan** düğmesine dokunun. Sunucu UDP desteklediğinde UDP üzerinden aramalar ve oyunlar dahil tüm uygulamalar ilk telefondan geçer.
   - iPhone: kurulum sayfasını açın, `/proxy.pac` adresini kopyalayın, ardından Ayarlar → Wi-Fi → i → Proxy’yi Yapılandır → Otomatik yolunu açıp URL alanına yapıştırın (veya **Adres** ve **Bağlantı noktası** değerlerini elle girin).
   - Uygulamasız Android: bu Wi-Fi ağının ayarlarını açın, manuel proxy seçin ve **Adres** ile **Bağlantı noktası** değerlerini girin.
5. İkinci telefonda bir site açmayı deneyin. İlk Android telefonda **Evet** düğmesine dokunun ve ikinci telefonda sayfayı yenileyin.

Elle proxy ayarları veya `/proxy.pac` kullanırken proxy’yi yok sayan uygulamalar adresinizi gösterebilir. İşiniz bitince önceki proxy ayarlarını geri yükleyin.

## Android’den USB veya Wi-Fi üzerinden bilgisayara

Standart [Android erişim noktası ve USB internet paylaşımı](https://support.google.com/android/answer/9059108), VPN uygulamalarını atlar ([VpnService](https://developer.android.com/reference/android/net/VpnService)). Bunun yerine **VPN’i paylaş** kullanın:

1. Android telefonda Workbench VPN’i bir sunucu üzerinden bağlayın.
2. USB kablosu için (Windows, Linux veya USB Ethernet desteklendiğinde macOS) bir veri kablosu bağlayın ve önce Android ağ ayarlarından USB internet paylaşımını açın. Kablosuz kullanım için erişim noktasını açın veya aynı Wi-Fi ağını kullanın.
3. **Daha fazla → VPN’i paylaş** yolunu açın ve **Paylaşımı aç** düğmesine dokunun. Uygulama yerel **Adres**, **Bağlantı noktası** (genellikle `8899`) ve `/proxy.pac` bağlantısını gösterir.
4. Bilgisayarda o `/proxy.pac` adresini veya elle HTTP/HTTPS **Adres** ve **Bağlantı noktası** değerlerini (kullanıcı adı ve parola boş) ayarlayın: Windows (Ayarlar → Ağ ve İnternet → Proxy), macOS (Sistem Ayarları → Ağ → Ayrıntılar → Proxy’ler), Linux ağ ayarları veya tek bir program.
5. Bilgisayarda herhangi bir siteyi açın ve Android telefonda **Evet** düğmesine dokunun.

Yalnızca proxy kullanan uygulamalar TCP trafiğini telefon üzerinden gönderir. UDP kullanan oyunlar ve proxy’yi yok sayan uygulamalar adresinizi gösterebilir. İşiniz bitince önceki proxy ayarını geri yükleyin. Paylaşım durursa VPN geri geldiğinde telefon paylaşımı sürdürmeyi dener. Yeni bir erişim noktası adresi yeniden onay gerektirebilir.

## iPhone’unuz varsa üç yol

iOS [Kişisel Erişim Noktası](https://support.apple.com/en-us/111785), mobil veriyi doğrudan paylaşır ve üçüncü taraf VPN uygulamalarını diğer cihazlara aktarmaz. Bunun yerine şu üç yoldan birini kullanın:

1. iPhone’da Kişisel Erişim Noktası’nı yalnızca internet için açın ve [bilgisayarda Proxy Workbench](connect.tr.md) veya [Android’de Workbench VPN](phone-android.tr.md) çalıştırın.
2. Aynı Wi-Fi’de [bilgisayarda Proxy Workbench](phone-iphone.tr.md) çalıştırın ve VPN’i iPhone ile diğer cihazlarla paylaşın (veya [Linux’ta ev ağ geçidi](home-gateway.tr.md) kullanın).
3. Bir [yönlendiricide](home-router.tr.md) [kendi sunucunuza](i-have-a-key.tr.md) bağlantı kurun ve her cihazda bağlantıyı denetleyin.

## İşe yaramadıysa

- Android telefon izin sormuyor. **Paylaşımı aç** düğmesine dokunmadan önce USB internet paylaşımını veya erişim noktasını açın ve cihazları yalıtan misafir Wi-Fi ağlarından kaçının.
- Durdurduktan sonra internet yok. İkinci telefonda veya bilgisayarda önceki proxy ayarlarını geri yükleyin.
- Gizlilik notu. Yabancıların ücretsiz sunucuları üzerinden parola girmeyin veya banka hesabınızı açmayın ([Ne kadar güvenli?](is-it-safe.tr.md)).

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
