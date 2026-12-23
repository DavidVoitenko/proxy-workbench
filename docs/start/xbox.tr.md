---
layout: guide
lang: tr
title: "VPN ile Xbox: erişim noktası, kablo veya yönlendirici"
description: "Xbox'ta proxy ayarı yoktur. Windows erişim noktası, bilgisayar kablosu veya yönlendirici kullanın."
entrance: open
order: 18.3
---

# VPN ile Xbox: erişim noktası, kablo veya yönlendirici

[English](xbox.md)

Xbox Series X|S ve Xbox One'ın ağ menüsünde proxy ayarı yoktur. Telefon veya bilgisayardan adres ve bağlantı noktası giremezsiniz. Tüm bilgisayar trafiğini VPN'den geçiren bir Windows bilgisayarı veya yönlendirici kullanın.

**Gereken düğme: Tüm bilgisayar**

## Windows bilgisayarda mobil erişim noktası

1. Windows'ta Proxy Workbench'i açın ve soldan **İnternet**'i seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.html) ve [güvenli biçimde açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **Bağlan**'a basın.
2. **Tüm yöntemler ve ayarlar** bölümünü açıp **Tüm bilgisayar**'ı etkinleştirin. Windows izin istediğinde **Evet**'e basın ve **Tüm tarayıcılar ve uygulamalar** görünene kadar bekleyin. [VPN'den geçecekleri seçin](whole-computer.tr.md).
3. Windows'ta **Ayarlar → Ağ ve internet → Mobil etkin nokta** bölümünü açın. Paylaşacağınız internet bağlantısını seçin, Wi-Fi'yi belirleyin, ağ adını ve parolasını not edin, ardından Mobil etkin noktayı açın.
4. Xbox'ta Xbox düğmesine basın ve **Profil ve sistem → Ayarlar → Genel → Ağ ayarları** bölümünü açın. Windows'un Wi-Fi ağına bağlanın.

Bazı Windows sürümlerinde Mobil etkin nokta, VPN tüneli yerine doğrudan Wi-Fi veya Ethernet bağdaştırıcısını paylaşabilir. Xbox hâlâ normal adresinizi veya bölgenizi gösteriyorsa aşağıdaki Ethernet kablosu yöntemini ya da yönlendiriciyi kullanın.

## Windows bilgisayardan Ethernet kablosu

1. Xbox'ı Ethernet kablosuyla Windows bilgisayara bağlayın. Proxy Workbench'te **Tüm bilgisayar** açık kalsın.
2. Windows'ta Win+R tuşlarına basın, `ncpa.cpl` yazıp Enter'a basın. Etkin VPN ağ bağdaştırıcısının Özellikler'ini açın, **Paylaşım** sekmesine gidin, diğer ağ kullanıcılarının bu bilgisayarın internet bağlantısını kullanmasına izin verin ve Xbox'a bağlı Ethernet bağdaştırıcısını seçin.
3. Xbox'ta **Profil ve sistem → Ayarlar → Genel → Ağ ayarları → Gelişmiş ayarlar** bölümünü açın. IP ayarlarıyla DNS ayarlarını **Otomatik** bırakın.

## Yönlendirici

Bu, Xbox için en güvenilir yoldur ve bilgisayar kapalı kalabilir. [Kendi sunucunuz](i-have-a-key.tr.md) gerekir. Proxy Workbench'te **Telefon ve diğer cihazlar → Yönlendirici** bölümünü açıp WireGuard veya OpenClash için dosya kaydedin. [TV, oyun konsolu veya yönlendirici](tv-console-router.tr.md) ve [yönlendirici kurulumu](../phone/other-devices.md#router) rehberlerine bakın.

## Neler VPN'den geçer, bağlantı nasıl geri alınır

- Windows tüneli veya yönlendirici Xbox trafiğini taşıdığında mağaza, video uygulamaları ve indirmeler VPN'den geçer.
- Çevrimiçi oyun ve grup sohbeti UDP kullanır. Ücretsiz sunucularda UDP yavaş olabilir veya NAT kısıtlı duruma gelebilir. UDP üzerinden çevrimiçi oyun için kendi sunucunuzun kurulu olduğu bir yönlendirici en güvenilir seçenektir.
- Xbox'ta kapatılacak bir proxy ayarı yoktur. İşiniz bitince Windows'ta Mobil etkin noktayı veya internet bağlantısı paylaşımını kapatın ve Xbox'ı normal ev Wi-Fi'nize ya da yönlendiricinize bağlayın.

## Çalışmadıysa

- **Xbox hâlâ normal adresinizi gösteriyor.** Windows Mobil etkin noktası VPN bağdaştırıcısını atlamış olabilir. VPN bağdaştırıcısından Ethernet kablosuyla paylaşım yapın veya yönlendirici kullanın.
- **Çevrimiçi oyun veya sesli sohbet çalışmıyor.** Ücretsiz sunucuda UDP veya NAT sorunu olabilir. Başka bir sunucu deneyin ya da yönlendiricide kendi sunucunuzu kullanın.
- **Kabloyu çıkarınca internet yok.** Xbox'ı ev Wi-Fi'nize yeniden bağlayın ve IP ile DNS ayarlarının **Otomatik** olduğunu kontrol edin.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [proje ekibine yazın](https://github.com/DavidVoitenko/proxy-workbench/discussions).
