---
layout: guide
lang: tr
title: "Bir site veya mesajlaşma uygulaması açılmıyor"
description: "Adresi yazın, neyin engel olduğunu öğrenin ve işe yarayabilecek tek bir düğme görün."
entrance: open
order: 1
---

# Bir site veya mesajlaşma uygulaması açılmıyor

[English](site-does-not-open.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **3.3.3'ten yeni bir sürüm gerekiyor.** Sürüm numarası, uygulama sayfasının en altında yazar. [Sürümler listesinde](https://github.com/DavidVoitenko/proxy-workbench/releases) daha yenisi yoksa bu düğmeler uygulamaya henüz gelmemiş demektir.
<!-- {% endcomment %} -->

Adresi yazın. Uygulama neyin engel olduğunu bulur ve işe yarayabilecek tek bir düğme önerir. Bu sayfa bilgisayar içindir. Telefondaysanız [Android](phone-android.tr.md) veya [iPhone](phone-iphone.tr.md) sayfasından başlayın.

**Size gereken düğme: Öğren**

## Ne yapmalısınız

1. Proxy Workbench'i açın. Tarayıcınızda bir sayfa olarak görünür. Uygulama sizde henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.html) ve [güvenle açın](../download-warnings.md#if-your-system-warns-about-a-download).
2. Solda **Açık internet** bölümünü seçin. İlk seferinde uygulama ne yapmak istediğinizi sorar: **Engellenen siteleri açmak** seçeneğine tıklayın.
3. **Bu site neden açılmıyor?** düğmesine tıklayın. Adres için bir kutu çıkar.
4. **Site adresi** alanına siteyi yazın, örneğin `example.org`. Mesajlaşma uygulaması için onun sitesini yazın: `whatsapp.com`, `signal.org` veya `discord.com`. Telegram'ın [kendi düğmesi](telegram.tr.md) var.
5. **Öğren** düğmesine tıklayın. Kısa bir süre sonra nedenini sade sözlerle, altında da yeşil bir düğme görürsünüz.
6. O yeşil düğmeye tıklayın ve yanındaki mesajda yazanı yapın.
7. Sitenin sayfasını yenileyin.

<!-- screenshot: ../assets/screenshots/open/why-result.png | alt: Sitenin neden açılmadığı ve işe yarayabilecek yeşil düğme -->

## Hangi düğmeyi görebilirsiniz

- **Siteyi sunucusuz aç.** Uygulama, engeli aşmak için ücretsiz bir yol arar. Yolun açık olduğu yazınca **Tarayıcı ve programların çoğu için kullan** düğmesine tıklayın.
- **Anahtar ekle.** Bu site yalnızca başka bir ülkedeki bir sunucu üzerinden açılır. [Anahtarım var](i-have-a-key.tr.md) · [Anahtarım yok](no-key.tr.md)
- **Bağlantı üzerinden aç.** Zaten bir anahtarınız var, uygulama onu kullanacak.
- **IP adresini değiştir.** Ağda sorun yok. Sizi kabul etmeyen, sitenin kendisi.

## İşe yaramadıysa

- **“Site buradan açılıyor.”** Ağınız onu engellemiyor. Sayfayı yenileyin veya tarayıcı eklentilerini kapatın.
- **Site açılıyor ama mesajlaşma uygulaması açılmıyor.** Mesajlaşma uygulaması başka adresler de kullanır. [Anahtarla bağlanın](i-have-a-key.tr.md).
- **“Bu bir tahmin.”** Bazı denemeler yanıtsız kaldı. Bir dakika bekleyip yeniden **Öğren** düğmesine tıklayın.
- **Yalnızca bankalar ve devlet hizmetleri açılıyor.** [Yalnızca izin verilen birkaç site açılıyor](allowed-sites-only.tr.md) sayfasını okuyun.
- **Solda “Açık internet” yok.** Bu bölüm yalnızca 3.3.3'ten yeni sürümlerde bulunur. Sizdeki sürümün numarası, uygulama sayfasının en altında yazar. Yeni sürümler [sürümler listesinde](https://github.com/DavidVoitenko/proxy-workbench/releases) yayımlanır.
- **Başka bir şey.** [Çalışmıyor: şimdi ne yapmalı](it-does-not-work.tr.md) sayfasını okuyun.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
