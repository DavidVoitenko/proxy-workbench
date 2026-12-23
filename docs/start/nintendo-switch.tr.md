---
layout: guide
lang: tr
title: "Nintendo Switch ve Switch 2: VPN bağlantısı"
description: "Switch ağ ayarlarına Android telefonunuzdan veya bilgisayarınızdan adresi ve bağlantı noktasını girin."
entrance: open
order: 18.2
---

# Nintendo Switch ve Switch 2: VPN bağlantısı

[English](nintendo-switch.md)

Nintendo Switch'e veya Switch 2'ye VPN uygulaması yükleyemezsiniz, ancak ağ ayarlarında elle proxy kurabilirsiniz. Aynı ağdaki bir Android telefon veya bilgisayar kullanın.

**Gereken düğme: VPN'yi TV ile paylaş** (Android)

## Android telefonla

1. Telefonda **Workbench VPN**'i bir sunucuya bağlayın. Sunucusuz modda paylaşım yapılamaz. Uygulamayı yükleme: [Android](phone-android.tr.md).
2. **Diğer → VPN'yi TV ile paylaş** bölümünü açın ve **Paylaşımı aç**'a dokunun. Ekranda bir adres ve bağlantı noktası görünür.
3. Switch'i veya Switch 2'yi aynı Wi-Fi ağına, telefonun erişim noktasına ya da aynı yönlendiriciye bağlayın.
4. Proxy ayarlarını açın: **HOME Menüsü → Sistem Ayarları → İnternet → İnternet Ayarları**. Kaydedilmiş ağınızı seçin, **Ayarları Değiştir**'i seçin ve **Proxy Ayarları**'nı **Açık** yapın. Switch ve Switch 2 sistem güncellemelerinde bir menü adı biraz farklıysa kaydedilmiş ağ ayarlarını açıp **Proxy**'yi bulun.
5. Telefonun adresini **Sunucu** alanına, bağlantı noktasını **Bağlantı Noktası** alanına girin. **Otomatik Kimlik Doğrulama** ayarını **Kapalı** bırakın. **Kaydet**'i, ardından **Tamam**'ı seçin.
6. Ağa bağlanın veya bağlantı testini başlatın. Telefon, cihazın size ait olup olmadığını sorar: **Evet**'e dokunun. Konsolda testi yeniden çalıştırın.

## Bilgisayarla

1. Bilgisayarda Proxy Workbench'i açın ve soldan **İnternet**'i seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.html) ve [güvenli biçimde açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **Bağlan**'a basın.
2. **Telefon ve diğer cihazlar**'a, ardından **TV ve oyun konsolu**, **Oyun konsolu veya proxy ayarı olan TV** ve **Adresi ve bağlantı noktasını gösterin** seçeneklerine basın.
3. Bu adresi ve bağlantı noktasını Switch veya Switch 2'de **Proxy Ayarları** bölümüne girip kaydedin.
4. Konsolda bağlantı testini çalıştırın. Bilgisayarda **Evet**'e basın, ardından testi tekrarlayın.

## Neler VPN'den geçer, bağlantı nasıl geri alınır

- Nintendo eShop, güncellemeler, indirmeler ve videolar VPN'den geçer.
- Çevrimiçi oyunlar çoğunlukla UDP kullanır ve proxy'yi atlar. Bunun için [kendi sunucunuzun](i-have-a-key.tr.md) kurulu olduğu bir yönlendirici gerekir. [TV, oyun konsolu veya yönlendirici](tv-console-router.tr.md) rehberine bakın.
- Telefonda verilen izin yalnızca geçerli oturum boyunca sürer. VPN veya Wi-Fi kesilirse paylaşım otomatik olarak durur.
- Paylaşım durduğunda veya bilgisayar kapalı olduğunda konsol internete bağlanamaz. **Proxy Ayarları**'nı **Kapalı** yapıp kaydedin.

## Çalışmadıysa

- **Telefon veya bilgisayar sormuyor.** Konsol ve bilgisayar aynı ev ağına bağlı olmalı. Misafir ağı cihazları birbirinden ayırır. Bilgisayar gelen bağlantılar için izin isterse izin verin.
- **Çalıştı ama sonra durdu.** Yönlendirici telefona veya bilgisayara yeni bir adres vermiş ya da telefondaki paylaşım durmuş olabilir. Adresi kontrol edip yeniden girin.
- **eShop açılıyor ama çevrimiçi oyun açılmıyor.** UDP üzerinden oyun trafiği proxy'yi atlar. Çevrimiçi oyun için yönlendirici gerekir.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [proje ekibine yazın](https://github.com/DavidVoitenko/proxy-workbench/discussions).
