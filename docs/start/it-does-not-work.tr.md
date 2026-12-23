---
layout: guide
lang: tr
title: "Çalışmıyor: şimdi ne yapmalı"
description: "Uygulamanın gösterdiği mesajı bulun ve hangi düğmeye basacağınıza bakın."
entrance: both
order: 16
---

# Çalışmıyor: şimdi ne yapmalı

[English](it-does-not-work.md)

Önce **Açık internet** bölümünün üstündeki büyük yazıya bakın. Neler olduğu orada yazar. Solda **Açık internet** yok mu? Bu bölüm yalnızca 3.3.3'ten yeni sürümlerde bulunur. Sizdeki sürümün numarası, uygulama sayfasının en altında yazar.

**Size gereken düğme: Hepsini denetle**

## Yazı ne anlama geliyor

| Ne görüyorsunuz | Ne yapmalısınız |
| --- | --- |
| **Bağlı değil** | Büyük yeşil düğmeye tıklayın. |
| Birkaç dakikadır **Bağlanıyor…** | Durdurmak için büyük düğmeye tıklayın. Sonra aşağıdaki adımlara geçin. |
| **Bağlandı. Siteleri açabilirsiniz** | Sitenin sayfasını yenileyin. Hâlâ açılmıyor mu? 3. adıma geçin. |
| **Bağlantı koptu. Yeniden bağlanıyor…** | Bir dakika bekleyin. Uygulama başka bir anahtar seçiyor. |
| **İnternet duraklatıldı** | Anahtarlar yanıt vermiyor ve **Bağlantı koparsa internete çıkma** kutusu işaretli. İnterneti geri getirmek için **Bağlantıyı kes** düğmesine tıklayın. İnternet o zaman anahtarsız çalışır: sağlayıcınız hangi siteleri açtığınızı yeniden görür. |
| **Durum öğrenilemedi** | Uygulamayı yeniden başlatın: saatin yanındaki simgesini bulun (Mac'te ekranın üstünde), **Çıkış (Quit)** seçeneğini seçin ve uygulamayı yeniden açın. |

## Ne yapmalısınız

1. **Anahtarlar ve ayarlar**, ardından **Anahtarlarım** başlığına ve **Hepsini denetle** düğmesine tıklayın. Çalışan anahtarın yanında bir sayı görünür, örneğin **84 ms**.
2. Hepsinde **Çalışmıyor** mu yazıyor? Yeni bir anahtar isteyin veya [anahtarsız bir yol](no-key.tr.md) seçin.
3. **Bu site neden açılmıyor?** düğmesine tıklayın, adresi yazın ve **Öğren** düğmesine tıklayın. Nedenini ve işe yarayabilecek bir düğme görürsünüz.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Denetimden sonra anahtar listesi: süreler ve Çalışmıyor işareti -->

## İnternet tamamen kesildi

Bu bölümün fotoğrafını şimdi çekin: internet yokken bu sayfayı açamazsınız.

1. Proxy Workbench'i başlatın. **Ayarları geri yükle** düğmesini görürseniz ona tıklayın. Görmezseniz **Bağlantıyı kes** düğmesine tıklayın.
2. Uygulama başlamıyor mu? Proxy'yi elle kapatın.
   - **Windows:** **Ayarlar → Ağ ve İnternet → Proxy** bölümünü açın. **Manuel proxy kurulumu** altında **Proxy sunucusu kullan** seçeneğini kapatın. Windows 11'de önce onun yanındaki düğmeye tıklayın, sonunda da **Kaydet** düğmesine basın.
   - **Mac:** **Sistem Ayarları → Ağ** bölümünü açın, bağlantınızı seçin, sonra **Ayrıntılar → Proxy** bölümüne girin. **Web proxy (HTTP)** ve **Güvenli web proxy (HTTPS)** seçeneklerini kapatın ve **Tamam** düğmesine tıklayın.

## İşe yaramadıysa

- **Sistem uygulamayı açmanıza izin vermiyor.** [Uygulamayı güvenle nasıl açacağınıza](../download-warnings.md#if-your-system-warns-about-a-download) bakın.
- **Çok az proxy var.** [Çalışan ücretsiz proxy bulun](find-free-proxies.tr.md) sayfasına bakın.
- **Birilerine sormak istiyorsunuz.** **Gelişmiş mod** düğmesini açın, **Nasıl çalışır** bölümüne girin ve **Sorun bildir** düğmesine tıklayın. Ne yaptığınızı anlatın, **Raporu kopyala** düğmesine tıklayın ve raporu [proje tartışmalarında](https://github.com/DavidVoitenko/proxy-workbench/discussions) paylaşın. Ücretsiz bir GitHub hesabı gerekir, o site de İngilizcedir. İngilizce veya Rusça yazabilirsiniz. Yazdıklarınızı herkes okuyabilir, bu yüzden anahtarlarınızı, parolalarınızı ve sunucu adreslerinizi asla yazmayın.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
