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

Soldan **İnternet** bölümünü seçip büyük yazıya bakın. Ne olduğunu söyler. Solda **İnternet** yok mu? [İndirme sayfasından](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) 4.0.0 veya daha yeni bir sürüm indirin.

**Size gereken düğme: Yeniden deneyin**

## Yazıda ne yazıyor

| Ne görüyorsunuz | Ne yapmalısınız |
| --- | --- |
| **Bağlı değil** | Büyük yuvarlak düğmeye basın. |
| Üç dakikadan uzun süredir **Sunucu aranıyor** | Durdurmak için düğmeye, ardından yeniden başlatmak için tekrar basın. |
| **Bağlandınız** veya **Açık, sunucusuz**, ancak site hâlâ açılmıyor | Sayfayı yenileyin. Hâlâ açılmıyorsa **Tüm yöntemler ve ayarlar**, ardından **Bir sitenin neden açılmadığını bulun** seçeneğine basıp [adresini yazın](site-does-not-open.tr.md). |
| **Zayıf bağlantı** | Bir dakika bekleyin. Uygulama başka bir sunucu seçiyor. |
| **Henüz olmadı** | **Yeniden dene** düğmesine basın, sonra başka bir Wi-Fi ağı veya telefon erişim noktası deneyin. |
| **İnternet yok** | Wi-Fi'yi veya kabloyu denetleyin. İnternet yoksa uygulama yardımcı olamaz. |

## Kendi proxy'niz yanıt vermiyor

1. **Tüm yöntemler ve ayarlar**, ardından **Deneyimli kullanıcılar için** ve **Sunucularım** düğmelerine basın.
2. **Hepsini denetle** düğmesine basın. Çalışan bir proxy'nin veya sunucunun yanında örneğin **84 ms** gibi bir süre görünür.
3. Hepsinde **Çalışmıyor** mu yazıyor? Satıcıdan başka bir proxy isteyin veya hepsini kaldırıp **Bağlan** düğmesine basın. Uygulama ücretsiz sunucuları arar.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Denetimden sonra sunucu listesi; yanıt süreleri ve Çalışmıyor işareti -->

<a id="internet-tamamen-kesildi"></a>

## İnternet tamamen kesildi

Bu kısmın fotoğrafını şimdi çekin: internet yokken bu sayfayı açamazsınız.

1. Proxy Workbench'i başlatıp **İnternet** bölümünü seçin. Bilgisayarın ağ ayarlarının geri gelmediğini mi söylüyor? **Ayrıntılar**, ardından **Ayarları geri yükle** düğmesine basın. Büyük düğmede **Bağlantıyı kes** yazıyorsa ona basın.
2. Uygulama başlamıyor mu? Proxy'yi elle kapatın.
   - **Windows:** **Ayarlar → Ağ ve İnternet → Proxy** bölümünü açın. **Elle proxy kurulumu** altında **Proxy sunucusu kullan** seçeneğini kapatın. Windows 11'de önce yanındaki düğmeye, en son da **Kaydet** düğmesine basın.
   - **Mac:** **Sistem Ayarları → Ağ** bölümünü açın, bağlantınızı seçin ve **Ayrıntılar → Proxy** bölümüne gidin. **Web proxy (HTTP)** ve **Güvenli web proxy (HTTPS)** seçeneklerini kapatıp **Tamam** düğmesine basın.

<a id="insanlara-danışın"></a>

## İnsanlara danışın

1. **Gelişmiş mod** seçeneğini açın, **Nasıl çalışır** bölümünü açıp **Sorun bildir** düğmesine basın.
2. Ne yaptığınızı anlatıp **Raporu kopyala** düğmesine basın.
3. Raporu [proje tartışmalarında](https://github.com/DavidVoitenko/proxy-workbench/discussions) paylaşın. İstediğiniz dilde yazabilirsiniz. Ücretsiz bir GitHub hesabı gerekir; site İngilizcedir.

Herkes okuyabilir; bağlantılarınızı, parolalarınızı veya sunucu adreslerinizi asla paylaşmayın.

## İşe yaramadıysa

- **Sistem uygulamayı açmanıza izin vermiyor.** [Uygulamayı güvenle nasıl açacağınıza](../program/download-warnings.md#if-your-system-warns-about-a-download) bakın.
- **Proxy sayısı az.** [Çalışan ücretsiz proxy bulun](find-free-proxies.tr.md) sayfasına bakın.
- **Telefondaki uygulama çalışmıyor.** [Android](phone-android.tr.md#işe-yaramadıysa) veya [iPhone](phone-iphone.tr.md#işe-yaramadıysa) sayfasına bakın.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
