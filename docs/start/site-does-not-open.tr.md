---
layout: guide
lang: tr
title: "Bir site veya mesajlaşma uygulaması açılmıyor"
description: "Adresi yazın, sorunu öğrenin ve işe yarayabilecek bir düğmeye basın."
entrance: open
order: 9
---

# Bir site veya mesajlaşma uygulaması açılmıyor

[English](site-does-not-open.md)

Adresi yazın. Uygulama sorunun nedenini bulup işe yarayabilecek bir düğme önerir.

**Size gereken düğme: Site açılmıyor mu?**

## Ne yapmalısınız

1. Proxy Workbench'i açın ve soldan **Açık internet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) ve [güvenle açın](../download-warnings.md#if-your-system-warns-about-a-download). Telefonda [Workbench VPN](phone-android.tr.md) uygulamasını açın.
2. **Site açılmıyor mu?** düğmesine basın.
3. Site adresini yazın, örneğin `example.org`. Mesajlaşma uygulaması için onun sitesini yazın: `whatsapp.com`, `signal.org` veya `discord.com`. Telegram'ın [kendi düğmesi](telegram.tr.md) var.
4. **Öğren** düğmesine basın. Kısa süre sonra, örneğin **İnternet sağlayıcınız bu siteyi engelliyor** gibi sade bir açıklama görürsünüz.
5. Açıklamanın altındaki büyük yeşil düğmeye basın. Örneğin **Workbench üzerinden aç** yazabilir.
6. Siteyi yenileyin.

<img src="../assets/screenshots/open/why-result.webp" alt="Sitenin neden açılmadığı ve işe yarayabilecek yeşil düğme" width="440">

## Hangi düğme çıkabilir

- **Workbench üzerinden aç.** Site burada engellenmiş. Uygulama bağlanıp siteyi açar.
- **Siteyi sunucu olmadan aç.** Uygulama, arada sunucu olmadan engeli aşmanın ücretsiz bir yolunu arar. Bu durumda site kendi adresinizi görür.
- **IP adresini değiştir.** Ağda sorun yok; site sizi kabul etmiyor. Başka bir adres işe yarayabilir.

**Bilmeniz gereken bir şey var.** Siteyi denetlemek için uygulama ona bilgisayarınızdan istek gönderir. Ağınız bunu normal bir ziyaret gibi görür.

## İşe yaramadıysa

- **“Site buradan açılıyor.”** Ağınız siteyi engellemiyor. Sayfayı yenileyin veya tarayıcı eklentilerini kapatın.
- **Site açılıyor ama mesajlaşma uygulaması açılmıyor.** Mesajlaşma uygulaması başka adresler de kullanır. [Bağlan](connect.tr.md) düğmesine basın.
- **“Bu bir tahmin.”** Bazı denemeler yanıt vermedi. Bir dakika bekleyip **Öğren** düğmesine yeniden basın.
- **Yalnızca bankalar gibi birkaç site açılıyor.** [Yalnızca izin verilen siteler açılıyor](allowed-sites-only.tr.md) sayfasını okuyun.
- **Bir yapay zekâ hizmeti sizi kabul etmiyor.** [ChatGPT ve diğer yapay zekâ hizmetleri](ai-services.tr.md) sayfasına bakın.
- **Başka bir sorun var.** [Çalışmıyor: şimdi ne yapmalı](it-does-not-work.tr.md) sayfasını okuyun.
