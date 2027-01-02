---
layout: guide
lang: tr
title: "VPN ile Xbox: erişim noktası, kablo veya yönlendirici"
description: "Xbox'ta proxy ayarı yoktur. İşe yarayan yöntemler: Windows erişim noktası, bilgisayardan kablo veya yönlendirici."
entrance: open
order: 19
---

# VPN ile Xbox: erişim noktası, kablo veya yönlendirici

[English](xbox.md)

Xbox Series X|S ve Xbox One'ın ağ menüsünde proxy ayarı yoktur. Ayarlar → Genel → Ağ ayarları → Gelişmiş ayarlar bölümünde yalnızca IP, DNS, alternatif MAC adresi, alternatif bağlantı noktası ve QoS etiketleri bulunur. Telefon veya bilgisayardan adres ve bağlantı noktası giremezsiniz. Tüm bilgisayar trafiğini VPN'den geçiren bir Windows bilgisayar veya yönlendirici kullanın.

**Gerekenler:** Xbox Series X|S veya Xbox One ve Proxy Workbench'in çalıştığı bir Windows bilgisayar ya da kendi sunucunuzun bulunduğu bir yönlendirici.

**Gereken düğme: Tüm bilgisayar**

## Windows bilgisayarda mobil erişim noktası

Windows 11 24H2 veya üzeri sürümlerde Proxy Workbench, VPN'li geçici bir Wi-Fi ağını tek düğmeyle başlatabilir:

1. Proxy Workbench'i kapatıp yönetici olarak çalıştırın.
2. Bir sunucu üzerinden bağlanın, **Tüm bilgisayar** ve **Adresimi her zaman gizle** seçeneklerini açın ve varsa uygulama istisnalarını kaldırın.
3. **Tüm yöntemler ve ayarlar → Telefon, TV, oyun konsolu veya yönlendirici bağlayın → TV ve oyun konsolu** bölümünü açıp **VPN’i Wi-Fi üzerinden paylaş** düğmesine basın.
4. Xbox'ta gösterilen Wi-Fi ağına yeni parolayla bağlanın ve konsolun ağ ayarlarında DNS'i elle `1.1.1.1` ve `1.0.0.1` olarak ayarlayın.
5. İşiniz bitince **Wi-Fi paylaşımını kapat ve ayarları geri yükle** düğmesine basın. Xbox'ta önceki DNS ayarlarınızı geri yükleyin. Paylaşım açıkken VPN kesilirse konsolun trafiği durur.

Daha eski Windows sürümlerinde yerleşik mobil etkin noktayı elle deneyebilirsiniz:

1. Windows'ta Proxy Workbench'i açın ve soldan **İnternet**'i seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenli biçimde açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **Bağlan**'a basın.
2. **Tüm yöntemler ve ayarlar** bölümünü açıp **Tüm bilgisayar**'ı açın. Windows izin istediğinde **Evet**'e basın ve **Tüm tarayıcılar ve uygulamalar** görünene kadar bekleyin. [VPN'den nelerin geçeceğini seçin](whole-computer.tr.md) rehberine bakın.
3. Windows'ta Ayarlar → Ağ ve internet → Mobil etkin nokta bölümünü açın. Paylaşacağınız internet bağlantısını ve yöntem olarak Wi-Fi'yi seçin, ağ adını ve parolasını not edin, ardından Mobil etkin noktayı açın.
4. Xbox'ta Xbox düğmesine basın, Profil ve sistem → Ayarlar → Genel → Ağ ayarları bölümünü açın ve Windows'un Wi-Fi ağına bağlanın.

Bazı Windows sürümlerinde Mobil etkin nokta, VPN tüneli yerine doğrudan fiziksel Wi-Fi veya Ethernet bağdaştırıcısını paylaşabilir. Xbox mağazasının veya uygulamalarının VPN ülkesini görüp görmediğini kontrol edin. Xbox hâlâ normal adresinizi veya bölgenizi gösteriyorsa Windows 11 24H2 ve üzeri sürümlerde yukarıdaki düğmeyi, aşağıdaki Ethernet kablosu yöntemini ya da yönlendiriciyi kullanın.

## Windows bilgisayardan Ethernet kablosu

1. Xbox'ı Ethernet kablosuyla Windows bilgisayara bağlayın. Proxy Workbench'te **Tüm bilgisayar** açık kalsın.
2. Windows'ta Win+R tuşlarına basın, `ncpa.cpl` yazıp Enter'a basın. Etkin VPN ağ bağdaştırıcısının Özellikler penceresini açın, Paylaşım sekmesine gidin, diğer ağ kullanıcılarının bu bilgisayarın internet bağlantısını kullanmasına izin verin ve Xbox'a bağlı Ethernet bağdaştırıcısını seçin.
3. Xbox'ta Profil ve sistem → Ayarlar → Genel → Ağ ayarları → Gelişmiş ayarlar bölümünü açın. IP ayarlarıyla DNS ayarlarını **Otomatik** bırakın.

## Yönlendirici

Xbox için en güvenilir yöntem budur ve bilgisayar kapalı kalabilir. [Kendi sunucunuz](i-have-a-key.tr.md) gerekir. Proxy Workbench'te **Tüm yöntemler ve ayarlar → Telefon, TV, oyun konsolu veya yönlendirici bağlayın** → **Yönlendirici** bölümünü açıp WireGuard veya OpenClash için bir dosya kaydedin. [TV, oyun konsolu veya yönlendirici](tv-console-router.tr.md) ve [yönlendirici kurulumu](../phone/other-devices.md#router) rehberlerine bakın.

Yönlendiriciye Ethernet kablosuyla bağlı, sürekli açık ve Docker kurulu bir Linux bilgisayarınız varsa [tüm ev için VPN](home-gateway.tr.md) yöntemini de kullanabilirsiniz: yönlendiriciyi değiştirmeden Xbox'ın IP, ağ geçidi ve DNS ayarlarını o kapsayıcıya yönlendirin. UDP üzerinden çevrimiçi oyun ve sesli sohbet için kendi sunucunuz yine de ücretsiz sunucudan daha iyidir.

## Xbox Cloud Gaming

[Microsoft'un gereksinimlerine](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming) göre bulut oyun için Ethernet veya 5 GHz Wi-Fi üzerinden en az 20 Mb/sn indirme hızı (1080p için en fazla 18 Mb/sn, 1440p için en fazla 30 Mb/sn), düşük gecikme ve düşük paket kaybı gerekir. Bilgisayarda [Hızı ve adresi kontrol edin](check-connection.tr.md) rehberine bakın; Android'de **Daha fazla → Oyunlar ve aramalar** ve **Daha fazla → Hız ve adres** bölümlerini açın ([Android](phone-android.tr.md)). Ücretsiz sunucular nadiren kararlı bir akış sağlar; [kendi sunucunuzu](i-have-a-key.tr.md) kullanın.

## Çalıştığını nasıl anlarsınız

Xbox'ın Ağ ayarları bölümünde Ağ bağlantısını test et seçeneğini çalıştırın, ardından mağazayı veya bir video uygulamasını açın. Mağaza ya da hizmet normal adresiniz yerine VPN ülkesini görüyorsa trafik VPN'den geçiyor demektir.

## Neler geçer ve bağlantı nasıl geri alınır

- Windows tüneli veya yönlendirici Xbox trafiğini taşıdığında mağaza, video uygulamaları ve indirmeler VPN'den geçer; UDP üzerinden çevrimiçi oyun ve sesli sohbet en iyi şekilde yönlendiricide kendi sunucunuzla çalışır.
- Xbox'ta kapatılacak bir proxy ayarı yoktur. İşiniz bitince Windows'ta Mobil etkin noktayı veya internet bağlantısı paylaşımını kapatın ve Xbox'ı normal ev Wi-Fi'nize ya da yönlendiricinize yeniden bağlayın.

## Çalışmadıysa

- **Xbox hâlâ normal adresinizi gösteriyor.** Windows Mobil etkin noktası VPN bağdaştırıcısını atlamış olabilir. VPN bağdaştırıcısından Ethernet kablosuyla paylaşım yapın veya yönlendirici kullanın.
- **Çevrimiçi oyun veya sesli sohbet çalışmıyor.** Ücretsiz sunucuda UDP veya NAT sorunu olabilir. Başka bir sunucu deneyin ya da yönlendiricide kendi sunucunuzu kullanın.
- **Kabloyu çıkarınca internet yok.** Xbox'ı ev Wi-Fi'nize yeniden bağlayın ve IP ile DNS ayarlarının Otomatik olduğunu kontrol edin.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
