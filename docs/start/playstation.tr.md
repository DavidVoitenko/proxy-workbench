---
layout: guide
lang: tr
title: "PlayStation: VPN ile PS5 ve PS4"
description: "PlayStation ağ ayarlarına Android telefonunuzdan veya bilgisayarınızdan adresi ve bağlantı noktasını girin."
entrance: open
order: 18.1
---

# PlayStation: VPN ile PS5 ve PS4

[English](playstation.md)

PlayStation'a VPN uygulaması yükleyemezsiniz, ancak ağ ayarlarında proxy kullanabilirsiniz. Aynı ev ağındaki bir Android telefon veya bilgisayar kullanın.

**Gereken düğme: VPN'yi TV ile paylaş** (Android)

## Android telefonla

1. Telefonda **Workbench VPN**'i bir sunucuya bağlayın. Sunucusuz modda paylaşım yapılamaz. Uygulamayı yükleme: [Android](phone-android.tr.md).
2. **Daha fazla → VPN'yi TV ile paylaş** bölümünü açın ve **Paylaşımı aç**'a dokunun. Ekranda bir adres ve bağlantı noktası görünür. Bu sayfayı açık tutun.
3. PlayStation'ı aynı Wi-Fi ağına, telefonun erişim noktasına veya aynı ev yönlendiricisine LAN kablosuyla bağlayın.
4. Konsolda proxy ayarlarını açın:
   - PS5'te **Ayarlar → Ağ → Ayarlar → İnternet Bağlantısını Ayarla** bölümüne gidin, ağınızı seçin, kumandadaki Options düğmesine basın, **Gelişmiş Ayarlar**'ı açın ve **Proxy Sunucusu**'nu bulun.
   - PS4'te **Ayarlar → Ağ → İnternet Bağlantısını Ayarla** bölümüne gidin, Wi-Fi veya LAN Kablosu'nu seçin, ardından **Özel**'i seçin. **Proxy Sunucusu** görünene kadar IP, DHCP, DNS ve MTU ayarlarını otomatik bırakın veya belirtmeyin.
   - Sistem güncellemesinden sonra bir menü adı farklıysa kaydedilmiş ağ ayarlarını açıp **Proxy Sunucusu**'nu bulun.
5. **Kullan**'ı seçin ve telefondaki adresle bağlantı noktasını girin. PlayStation'da proxy için kullanıcı adı veya parola alanı yoktur.
6. **İnternet Bağlantısını Test Et**'i çalıştırın. Telefon, cihazın size ait olup olmadığını sorar: **Evet**'e dokunun. PlayStation'da internet testini yeniden çalıştırın.

## Bilgisayarla

1. Bilgisayarda Proxy Workbench'i açın ve soldan **İnternet**'i seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.html) ve [güvenli biçimde açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **Bağlan**'a basın.
2. **Telefon ve diğer cihazlar**'a, ardından **TV ve oyun konsolu**, **Oyun konsolu veya proxy ayarı olan TV** ve **Adresi ve bağlantı noktasını gösterin** seçeneklerine basın.
3. Bu adresi ve bağlantı noktasını PS5 veya PS4'te aynı **Proxy Sunucusu** menüsüne girin.
4. PlayStation'da internet testini çalıştırın. Bilgisayarda **Evet**'e basın, ardından konsoldaki testi tekrarlayın.

## Neler VPN'den geçer, bağlantı nasıl geri alınır

- PlayStation Store, video uygulamaları ve oyun indirmeleri VPN'den geçer.
- Çevrimiçi oyunlar çoğunlukla UDP kullanır ve proxy'yi atlar. Bunun için [kendi sunucunuzun](i-have-a-key.tr.md) kurulu olduğu bir yönlendirici gerekir. [TV, oyun konsolu veya yönlendirici](tv-console-router.tr.md) rehberine bakın.
- Telefonda verilen izin yalnızca geçerli oturum boyunca sürer. VPN veya Wi-Fi kesilirse paylaşım otomatik olarak durur.
- Paylaşım durduğunda veya bilgisayar kapalı olduğunda PlayStation internete bağlanamaz. Aynı ağ menüsünde **Proxy Sunucusu**'nu **Kullanma** olarak ayarlayın.

## Çalışmadıysa

- **Telefon veya bilgisayar sormuyor.** Konsol ve bilgisayar aynı ev ağına bağlı olmalı. Misafir ağı cihazları birbirinden ayırır. Bilgisayar gelen bağlantılar için izin isterse izin verin.
- **Çalıştı ama sonra durdu.** Yönlendirici telefona veya bilgisayara yeni bir adres vermiş ya da telefondaki paylaşım durmuş olabilir. Adresi kontrol edip yeniden girin.
- **Mağaza açılıyor ama çevrimiçi oyun açılmıyor.** UDP üzerinden oyun trafiği proxy'yi atlar. Çevrimiçi oyun için yönlendirici gerekir.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [proje ekibine yazın](https://github.com/DavidVoitenko/proxy-workbench/discussions).
