---
layout: guide
lang: tr
title: "PlayStation: VPN ile PS5 ve PS4"
description: "PlayStation ağ ayarlarına Android telefonunuzdan veya bilgisayarınızdan adresi ve bağlantı noktasını girin."
entrance: open
order: 17
---

# PlayStation: VPN ile PS5 ve PS4

[English](playstation.md)

PlayStation'a VPN uygulaması yükleyemezsiniz ama proxy ayarlayabilirsiniz ([Sony kılavuzu](https://www.playstation.com/en-us/support/connectivity/internet-connect-playstation/)). PlayStation yalnızca IPv6 kullanan ağları desteklemez.

**Gerekenler:** PS5 veya PS4 ve aynı ev Wi-Fi ağına ya da telefonun erişim noktasına bağlı bir Android telefon veya bilgisayar (ya da kabloyla aynı yönlendiriciye bağlı). Misafir Wi-Fi ağı cihazları birbirinden ayırır ve çalışmaz.

**Gereken düğme: VPN’i paylaş** (Android)

## Android telefonla

1. Telefonda **Workbench VPN**'i bir sunucu üzerinden bağlayın. Sunucusuz modda paylaşım yapılamaz. Uygulamayı yükleme: [Android](phone-android.tr.md).
2. **Daha fazla → VPN’i paylaş** bölümünü açın ve **Paylaşımı aç**'a dokunun. Bu sayfayı açık tutun: adımların hemen altında **Adres** ve **Bağlantı noktası** görünür (bağlantı noktası genellikle `8899` olur).
3. PlayStation'ı aynı Wi-Fi ağına, telefonun erişim noktasına veya LAN kablosuyla aynı ev yönlendiricisine bağlayın.
4. Konsolda proxy ayarlarını açın:
   - PS5'te **Ayarlar → Ağ → Ayarlar → İnternet Bağlantısını Ayarla** bölümüne gidin. Wi-Fi veya LAN ağınızı seçin, DualSense kumandasındaki **OPTIONS** düğmesine basın, **Gelişmiş Ayarlar**'ı seçin ve **Proxy Sunucusu**'nu açın.
   - PS4'te **Ayarlar → Ağ → İnternet Bağlantısını Ayarla** bölümüne gidin, **Wi-Fi Kullan** veya **LAN Kablosu Kullan**'ı, ardından **Özel**'i seçin. **Proxy Sunucusu** görünene kadar **IP Adresi Ayarları**'nı **Otomatik**, **DHCP Ana Bilgisayar Adı**'nı **Belirtme**, **DNS Ayarları**'nı **Otomatik** ve **MTU Ayarları**'nı **Otomatik** bırakın.
5. **Proxy Sunucusu**'nu **Kullan** yapın ve ilgili alanları tam olarak doldurun: **Adres** (telefonda veya bilgisayarda görünen **Adres**) ve **Bağlantı Noktası Numarası** (telefonda veya bilgisayarda görünen **Bağlantı noktası**). Giriş alanı yoktur. **Bitti**'yi seçin.
6. Konsolda **İnternet Bağlantısını Test Et**'i çalıştırın. Telefon, cihazın size ait olup olmadığını sorar: **Evet**'e dokunun. Konsolda **İnternet Bağlantısını Test Et**'i yeniden çalıştırın.

**Çalıştığını nasıl anlarsınız:** PlayStation'daki bağlantı testi başarılı olur, konsolun adresi telefondaki **İzin verilen cihazlar** bölümünde görünür ve mağaza veya video VPN ülkesinde açılır.

## Bilgisayarla

1. Bilgisayarda Proxy Workbench'i açın ve soldan **İnternet**'i seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenli biçimde açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **Bağlan**'a basın.
2. **Tüm yöntemler ve ayarlar → Telefon, TV, oyun konsolu veya yönlendirici bağlayın**'a, ardından **TV ve oyun konsolu**, **Oyun konsolu veya proxy ayarı olan TV** ve **Adresi ve bağlantı noktasını gösterin** seçeneklerine basın. Bu sayfada **Adres** ve **Bağlantı noktası** görünür (bağlantı noktası genellikle `8888`, `8080` veya `3128` olur). Parolasız bir halka açık Wi-Fi kullanıyorsanız, ağı başkalarıyla paylaştığınız için uygulama önce izin ister.
3. Bu adresi ve bağlantı noktasını PS5 veya PS4'te aynı **Proxy Sunucusu** menüsüne girin ve **Kullan**'ı seçin.
4. PlayStation'da **İnternet Bağlantısını Test Et**'i çalıştırın. Bilgisayarda **Evet, izin verin**'e basın, ardından konsolda **İnternet Bağlantısını Test Et**'i yeniden çalıştırın.

**Çalıştığını nasıl anlarsınız:** bilgisayar, konsolun adresinin yanında **Bu bilgisayar üzerinden çalışıyor.** ifadesini gösterir ve PlayStation testi başarılı olur.

Windows 11 24H2 veya sonraki sürümlerde VPN'in kendisini proxy ayarı olmadan geçici bir Wi-Fi ağı üzerinden de paylaşabilirsiniz: Proxy Workbench'i yönetici olarak çalıştırın, **Tüm bilgisayar** ve **Adresimi her zaman gizle** seçenekleriyle bir sunucuya bağlanın, **TV ve oyun konsolu** altında **VPN’i Wi-Fi üzerinden paylaş** düğmesine basın, PlayStation'da bu ağa katılın ve DNS ayarlarını elle `1.1.1.1` ve `1.0.0.1` olarak girin. Bu yöntem UDP trafiğini de (çevrimiçi oyun ve sesli sohbet) taşır ve VPN kesilirse doğrudan interneti engeller. Durdurmak için **Wi-Fi paylaşımını kapat ve ayarları geri yükle** düğmesine basın.

## Neler VPN'den geçer, bağlantı nasıl geri alınır

- PlayStation Store, video uygulamaları ve oyun indirmeleri VPN'den geçer (yalnızca TCP).
- Çevrimiçi oyunlar çoğunlukla UDP kullanır ve proxy'yi atlar. Çevrimiçi oyun için bir yönlendiricide [kendi sunucunuz](i-have-a-key.tr.md), Windows 11 24H2 ve sonraki sürümlerde geçici Wi-Fi ağı (yukarıda anlatılan) veya kendi sunucunuzla kablolu bir Linux bilgisayarda [tüm ev için VPN](home-gateway.tr.md) gerekir (ücretsiz sunucular mağaza, video ve indirmelere uygundur; arkadaşlarla çevrimiçi oyuna değil). [TV, oyun konsolu veya yönlendirici](tv-console-router.tr.md) rehberine bakın.
- Android telefonda izin yalnızca bu oturum boyunca geçerlidir. VPN veya Wi-Fi kesilirse paylaşım otomatik olarak durur. Bitirmek için cihazın yanındaki **Bağlantıyı kes**'e veya **Paylaşımı kapat**'a dokunun.
- Bilgisayarda erişim aynı ev ağında yeniden başlatmadan sonra da kayıtlı kalır (aynı anda en fazla 8 cihaz). Bitirmek için cihazın yanındaki **Kaldır**'ı veya **Tüm cihazlar için kapatın**'ı kullanın.
- Paylaşım durduğunda veya bilgisayar kapalı olduğunda PlayStation'ın interneti olmaz. Aynı **Proxy Sunucusu** menüsünü açın ve **Kullanma** olarak ayarlayın.

## Çalışmadıysa

- **Telefon veya bilgisayar sormuyor.** Konsol misafir Wi-Fi'de değil, aynı ev ağında olmalı. Bilgisayar güvenlik duvarı gelen bağlantılar için izin isterse izin verin.
- **Çalıştı ama sonra durdu.** Yönlendirici telefona veya bilgisayara yeni bir adres vermiş ya da telefondaki paylaşım durmuş olabilir. Ekranı yeniden kontrol edip güncel adresi ve bağlantı noktasını konsola girin.
- **Mağaza açılıyor ama çevrimiçi oyun açılmıyor.** UDP üzerinden oyun trafiği proxy'yi atlar. Çevrimiçi oyun için kendi sunucunuzun kurulu olduğu bir yönlendirici gerekir.
- **Paylaşımı kapattıktan sonra internet yok.** PlayStation'da **Proxy Sunucusu**'nu yeniden **Kullanma** olarak ayarlayın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
