---
layout: guide
lang: tr
title: "Çalışmıyor: şimdi ne yapmalı"
description: "Uygulamanın gösterdiği mesajı bulun ve hangi düğmeye basacağınızı öğrenin."
entrance: both
order: 30
---

# Çalışmıyor: şimdi ne yapmalı

[English](it-does-not-work.md)

**Açık internet** bölümünün üstündeki büyük yazıya bakın. Ne olduğunu söyler. Solda **Açık internet** yok mu? [İndirme sayfasından](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) 4.0.0 veya daha yeni bir sürüm indirin.

**Size gereken düğme: Yeniden dene**

## Yazıda ne yazıyor

| Ne görüyorsunuz | Ne yapmalısınız |
| --- | --- |
| **Bağlı değil** | Büyük yuvarlak düğmeye basın. |
| Üç dakikadan uzun süredir **Sunucu aranıyor** | Durdurmak için düğmeye, ardından yeniden başlatmak için tekrar basın. |
| **Bağlandınız**, ancak site hâlâ açılmıyor | Sayfayı yenileyin. Hâlâ açılmıyorsa **Site açılmıyor mu?** düğmesine basıp [adresini yazın](site-does-not-open.tr.md). |
| **Bağlantı zayıf** | Bir dakika bekleyin. Uygulama başka bir sunucu seçiyor. |
| **Henüz olmadı** | **Yeniden dene** düğmesine basın, sonra başka bir Wi-Fi ağı veya telefon erişim noktası deneyin. |
| **İnternet yok** | Wi-Fi'yi veya kabloyu denetleyin. İnternet yoksa uygulama yardımcı olamaz. |

## Kendi sunucunuz yanıt vermiyor

1. **Tüm yollar ve ayarlar**, ardından **Anahtarlarımı seç veya denetle** düğmesine basın.
2. **Hepsini denetle** düğmesine basın. Çalışan sunucunun yanında örneğin **84 ms** gibi bir süre görünür.
3. Hepsinde **Çalışmıyor** mu yazıyor? Yeni bir bağlantı isteyin veya sunucuları kaldırıp **Bağlan** düğmesine basın. Uygulama ücretsiz sunucuları arar.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Denetimden sonra sunucu listesi; yanıt süreleri ve Çalışmıyor işareti -->

## İnternet tamamen kesildi

Bu kısmın fotoğrafını şimdi çekin: internet yokken bu sayfayı açamazsınız.

1. Proxy Workbench'i başlatın. **Ayarları geri yükle** düğmesini görürseniz basın. Görmüyorsanız **Bağlantıyı kes** düğmesine basın.
2. Uygulama başlamıyor mu? Proxy'yi elle kapatın.
   - **Windows:** **Ayarlar → Ağ ve İnternet → Proxy** bölümünü açın. **Elle proxy kurulumu** altında **Proxy sunucusu kullan** seçeneğini kapatın. Windows 11'de önce yanındaki düğmeye, en son da **Kaydet** düğmesine basın.
   - **Mac:** **Sistem Ayarları → Ağ** bölümünü açın, bağlantınızı seçin ve **Ayrıntılar → Proxy'ler** bölümüne gidin. **Web proxy (HTTP)** ve **Güvenli web proxy (HTTPS)** seçeneklerini kapatıp **Tamam** düğmesine basın.

## İnsanlara danışın

1. **Gelişmiş mod** seçeneğini açın, **Nasıl çalışır** bölümünü açıp **Sorun bildir** düğmesine basın.
2. Ne yaptığınızı anlatıp **Raporu kopyala** düğmesine basın.
3. Raporu [proje tartışmalarında](https://github.com/DavidVoitenko/proxy-workbench/discussions) paylaşın. İstediğiniz dilde yazabilirsiniz. Ücretsiz bir GitHub hesabı gerekir; site İngilizcedir.

Herkes okuyabilir; bağlantılarınızı, parolalarınızı veya sunucu adreslerinizi asla paylaşmayın.

## İşe yaramadıysa

- **Sistem uygulamayı açmanıza izin vermiyor.** [Uygulamayı güvenle nasıl açacağınıza](../download-warnings.md#if-your-system-warns-about-a-download) bakın.
- **Proxy sayısı az.** [Çalışan ücretsiz proxy bulun](find-free-proxies.tr.md) sayfasına bakın.
- **Telefondaki uygulama çalışmıyor.** [Android](phone-android.tr.md#işe-yaramadıysa) veya [iPhone](phone-iphone.tr.md#işe-yaramadıysa) sayfasına bakın.
