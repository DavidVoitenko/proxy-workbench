---
layout: guide
lang: tr
title: "Nintendo Switch ve Switch 2 ile VPN bağlantısı"
description: "Android telefonunuzdan veya bilgisayarınızdan aldığınız adresi ve bağlantı noktasını Switch ağ ayarlarına girin."
entrance: open
order: 18
---

# Nintendo Switch ve Switch 2 ile VPN bağlantısı

[English](nintendo-switch.md)

Nintendo Switch’e veya Switch 2’ye VPN uygulaması yükleyemezsiniz, ancak ağ ayarlarında elle proxy kurabilirsiniz. Proxy, konsolun web trafiğini VPN üzerinden gönderen telefonunuzun veya bilgisayarınızın adresidir.

**Gerekenler:** Nintendo Switch veya Switch 2 ve aynı ev Wi-Fi ağına ya da telefonun erişim noktasına bağlı (veya aynı yönlendiriciye kabloyla bağlı) bir Android telefon ya da bilgisayar. Misafir Wi-Fi ağı cihazları birbirinden ayırır ve çalışmaz.

**Gereken düğme: VPN’i paylaş** (Android)

## Android telefonla

1. Telefonda **Workbench VPN**’i bir sunucu üzerinden bağlayın. Doğrudan bağlantı modunda paylaşım yapılamaz. Uygulamayı yükleme: [Android](phone-android.tr.md).
2. Ana sayfada **VPN’i TV ile paylaş** seçeneğine dokunun (veya **Daha fazla → VPN’i paylaş** bölümünü açın) ve **Paylaşımı aç** düğmesine dokunun. Bu sayfayı açık tutun: **Adres** ve **Bağlantı noktası** adımların hemen altında görünür (bağlantı noktası genellikle `8899` olur).
3. Switch’i veya Switch 2’yi aynı Wi-Fi ağına, telefonun erişim noktasına ya da aynı yönlendiriciye LAN kablosuyla bağlayın.
4. Proxy ayarlarını açın ([Nintendo rehberi](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22411)): HOME Menüsü → Sistem Ayarları → İnternet → İnternet Ayarları. Wi-Fi için Kayıtlı Ağlar altında ağınızı seçin; Switch 2’de dock üzerinden kablolu (LAN) bağlantı için Kayıtlı Ağlar altında Kablolu Bağlantı’yı seçin. Ayarları Değiştir → Proxy Ayarları → Açık yolunu izleyin.
5. Telefon adresini Sunucu alanına, bağlantı noktasını Bağlantı Noktası alanına girin. Otomatik Kimlik Doğrulama ayarını Kapalı tutun (kullanıcı adı ve parola alanlarını boş bırakın). Kaydet’i, ardından **Tamam**’ı seçin.
6. Ağa bağlanın veya Bağlantı Testi’ni başlatın. Telefon cihazın size ait olup olmadığını sorar: **Evet**’e dokunun. Konsolda Bağlantı Testi’ni yeniden çalıştırın.

**Çalıştığını nasıl anlarsınız:** Bağlantı Testi başarılı olur, konsolun adresi telefonda **İzin verilen cihazlar** altında görünür ve Nintendo eShop ya da video VPN ülkesinde açılır.

## Bilgisayarla

1. Bilgisayarda Proxy Workbench’i açın ve soldan **İnternet**’i seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenli biçimde açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **Bağlan**’a basın.
2. **Tüm yöntemler ve ayarlar → Telefon, TV, oyun konsolu veya yönlendirici bağlayın**’a, ardından **TV ve oyun konsolu**, **Oyun konsolu veya proxy ayarı olan TV** ve **Adresi ve bağlantı noktasını gösterin** seçeneklerine basın. Bu sayfada **Adres** ve **Bağlantı noktası** görünür (bağlantı noktası genellikle `8888`, `8080` veya `3128` olur). Parolasız bir ortak Wi-Fi ağındaysanız, bu ağı yabancılarla paylaştığınız için uygulama önce sorar.
3. Bu adresi ve bağlantı noktasını Switch veya Switch 2’de Proxy Ayarları’na girin, Otomatik Kimlik Doğrulama’yı Kapalı bırakın ve Kaydet’i, ardından **Tamam**’ı seçin.
4. Konsolda Bağlantı Testi’ni çalıştırın. Bilgisayarda **Evet, izin verin**’e basın, ardından Bağlantı Testi’ni tekrarlayın.

**Çalıştığını nasıl anlarsınız:** Bilgisayar konsol adresinin yanında **Bu bilgisayar üzerinden çalışıyor.** ifadesini gösterir ve Bağlantı Testi başarılı olur.

## VPN’den neler geçer ve bağlantı nasıl geri alınır

- Nintendo eShop, güncellemeler, indirmeler ve videolar VPN’den geçer (yalnızca TCP).
- Çevrimiçi oyunlar çoğunlukla UDP kullanır ve proxy’yi atlar. Çevrimiçi oyun için [kendi sunucunuzun](i-have-a-key.tr.md) bulunduğu bir yönlendirici gerekir. [TV, oyun konsolu veya yönlendirici](tv-console-router.tr.md) rehberine bakın.
- Android telefonda izin yalnızca bu oturum boyunca geçerlidir. VPN veya Wi-Fi bağlantısı kesilirse paylaşım otomatik olarak durur. Cihazın yanındaki **Kes**’e veya **Paylaşımı kapat**’a dokunarak paylaşımı bitirin.
- Bilgisayarda erişim aynı ev ağında yeniden başlatmanın ardından da kayıtlı kalır (aynı anda en fazla 8 cihaz). Cihazın yanındaki **Kaldır**’ı veya **Tüm cihazlar için kapatın**’ı kullanarak erişimi bitirin.
- Paylaşım durduğunda veya bilgisayar kapalı olduğunda konsol internete bağlanamaz. Proxy Ayarları’nı Kapalı yapıp Kaydet’i seçin.

## Çalışmadıysa

- **Telefon veya bilgisayar sormuyor.** Konsol misafir Wi-Fi’de değil, aynı ev ağında olmalı. Bilgisayar güvenlik duvarı gelen bağlantılar için izin isterse izin verin.
- **Çalıştı ama sonra durdu.** Yönlendirici telefona veya bilgisayara yeni bir adres vermiş ya da telefondaki paylaşım durmuş olabilir. Ekranı yeniden kontrol edip güncel adresi ve bağlantı noktasını girin.
- **eShop açılıyor ama çevrimiçi oyun açılmıyor.** UDP üzerinden oyun trafiği proxy’yi atlar. Çevrimiçi oyun için kendi sunucunuzun bulunduğu bir yönlendirici gerekir.
- **Paylaşımı kapattıktan sonra internet yok.** Switch veya Switch 2’de Proxy Ayarları’nı Kapalı yapıp kaydedin.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
