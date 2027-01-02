---
layout: guide
lang: tr
title: "Bir site veya mesajlaşma uygulaması açılmıyor"
description: "Adresi yazın, sorunu öğrenin ve işe yarayabilecek bir düğmeye basın."
entrance: both
order: 2
---

# Bir site veya mesajlaşma uygulaması açılmıyor

[English](site-does-not-open.md)

Adresi yazın. Uygulama sorunun nedenini bulup işe yarayabilecek bir düğme önerir.

**Size gereken düğme: Bir sitenin neden açılmadığını bulun**

## Ne yapmalısınız

1. Proxy Workbench'i açın ve soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download). Android telefonda [Workbench VPN](phone-android.tr.md) uygulamasını açıp **Daha fazla**, ardından **Bir site açılmıyor mu?** seçeneğine dokunun. Siteyi yazıp **Denetle** düğmesine dokunun; uygulama ne yapacağınızı söyler.
2. **Tüm yöntemler ve ayarlar**, ardından **Bir sitenin neden açılmadığını bulun** düğmesine basın.
3. Site adresini yazın, örneğin `example.org`. Mesajlaşma uygulaması için onun sitesini yazın: `whatsapp.com`, `signal.org` veya `discord.com`. Telegram'ın [kendi düğmesi](telegram.tr.md) var.
4. **Öğren** düğmesine basın. Kısa süre sonra, örneğin **Ağınız bu siteyi engelliyor** gibi sade bir açıklama görürsünüz.
5. Açıklamanın altındaki büyük yeşil düğmeye basın. Örneğin **Sunucu üzerinden açın** yazabilir.
6. Siteyi yenileyin.

<img src="../assets/screenshots/open/why-result.webp" alt="Sitenin neden açılmadığı ve işe yarayabilecek yeşil düğme" width="440">

## Hangi düğme çıkabilir

- **Sunucu üzerinden açın.** Site burada engellenmiş. Uygulama bağlanıp siteyi açar.
- **Siteyi sunucusuz aç**, **Diğer yollar** altında. Uygulama, arada sunucu olmadan engeli aşmanın ücretsiz bir yolunu arar. Bu durumda site kendi adresinizi görür.
- **IP adresini değiştir** veya kendi sunucunuz yoksa **Kendi sunucum olmadan yollar**. Ağda sorun yok; site sizi kabul etmiyor. Başka bir adres işe yarayabilir.

**Bilmeniz gereken bir şey var.** Siteyi denetlemek için uygulama ona bilgisayarınızdan istek gönderir. Ağınız bunu normal bir ziyaret gibi görür.

## İşe yaramadıysa

- **“Site buradan açılıyor.”** Ağınız siteyi engellemiyor. Sayfayı yenileyin veya tarayıcı eklentilerini kapatın.
- **Site açılıyor ama mesajlaşma uygulaması açılmıyor.** Mesajlaşma uygulaması başka adresler de kullanır. [**Bağlan**](connect.tr.md) düğmesine basın.
- **“Bu bir tahmin.”** Bazı denemeler yanıt vermedi. Bir dakika bekleyip **Öğren** düğmesine yeniden basın.
- **Yalnızca bankalar gibi birkaç site açılıyor.** [Yalnızca izin verilen siteler açılıyor](allowed-sites-only.tr.md) sayfasını okuyun.
- **Bir yapay zekâ hizmeti sizi kabul etmiyor.** [ChatGPT ve diğer yapay zekâ hizmetleri](ai-services.tr.md) sayfasına bakın.
- **Başka bir sorun var.** [Çalışmıyor: şimdi ne yapmalı](it-does-not-work.tr.md) sayfasını okuyun.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
