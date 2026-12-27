---
layout: guide
lang: tr
title: "Çalışmıyor: şimdi ne yapmalı"
description: "Uygulamanın gösterdiği mesajı bulun ve hangi düğmeye basacağınızı öğrenin."
entrance: both
order: 1
---

# Çalışmıyor: şimdi ne yapmalı

[English](it-does-not-work.md)

**iPhone / iPad**. sing-box’ta seçili profili ve VPN anahtarını kontrol edin. Kestirme çalışmazsa VPN’i oradan açın. Sunucu listesini yenileyin, başka bir ülke deneyin ve tekrar kontrol edin. [Ek ayarlar nasıl kullanılır?](iphone-auto-switch.tr.md) · [Uygulama ve App Store olmadan](iphone-built-in-vpn.tr.md)

Bilgisayarda soldan **İnternet** bölümünü seçip büyük yazıya bakın: ne olduğunu söyler. Android telefonda [Her şey yolunda mı](#her-şey-yolunda-mı) ile başlayın. Solda **İnternet** yok mu? [İndirme sayfasından](https://proxyworkbench.com/download.tr.html) 4.0.0 veya daha yeni bir sürüm indirin.

**Size gereken düğme: Yeniden deneyin**

## Yazıda ne yazıyor

| Ne görüyorsunuz | Ne yapmalısınız |
| --- | --- |
| **Bağlı değil** | Büyük yuvarlak düğmeye basın. |
| Üç dakikadan uzun süredir **Sunucu aranıyor** | Durdurmak için düğmeye, ardından yeniden başlatmak için tekrar basın. |
| **Bağlandınız** veya **Açık, sunucusuz**, ancak site hâlâ açılmıyor | Sayfayı yenileyin. Hâlâ açılmıyorsa **Tüm yöntemler ve ayarlar**, ardından **Bir sitenin neden açılmadığını bulun** seçeneğine basıp [adresini yazın](site-does-not-open.tr.md). |
| **Zayıf bağlantı** | Bir dakika bekleyin. Uygulama başka bir sunucu seçiyor. |
| **Henüz olmadı** | **Yeniden deneyin** düğmesine basın, sonra başka bir Wi-Fi ağı veya telefon erişim noktası deneyin. |
| **İnternet yok** | Wi-Fi'yi veya kabloyu denetleyin. İnternet yoksa uygulama yardımcı olamaz. |

## Kendi proxy'niz yanıt vermiyor

1. **Tüm yöntemler ve ayarlar**, ardından **Deneyimli kullanıcılar için** ve **Sunucularım** düğmelerine basın.
2. **Hepsini denetle** düğmesine basın. Çalışan bir proxy'nin veya sunucunun yanında örneğin **84 ms** gibi bir süre görünür.
3. Hepsinde **Çalışmıyor** mu yazıyor? Satıcıdan başka bir proxy isteyin. Ya da hepsini kaldırıp **İnternet** bölümüne dönün ve **Bağlan** düğmesine basın: uygulama ücretsiz sunucuları arar.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Denetimden sonra sunucu listesi; yanıt süreleri ve Çalışmıyor işareti -->

<a id="internet-tamamen-kesildi"></a>
## İnternet tamamen kesildi

Bu kısmın fotoğrafını şimdi çekin: internet yokken bu sayfayı açamazsınız.

1. Proxy Workbench'i başlatıp **İnternet** bölümünü seçin. Bilgisayarın ağ ayarlarının geri gelmediğini mi söylüyor? **Ayrıntılar**, ardından **Ayarları geri yükle** düğmesine basın. Büyük düğmede **Bağlantıyı kes** yazıyorsa ona basın.
2. Uygulama başlamıyor mu? Proxy'yi elle kapatın.
   - **Windows:** **Ayarlar → Ağ ve İnternet → Proxy** bölümünü açın ve **El ile proxy kurulumu**'nu bulun. Windows 11'de **Proxy sunucusu kullan** seçeneğinin yanındaki düğmeye basın, anahtarı kapatın ve **Kaydet** düğmesine basın. Windows 10'da **Proxy sunucusu kullan** seçeneğini kapatın.
   - **Mac:** **Sistem Ayarları → Ağ** bölümünü açın, bağlantınızı seçin ve **Ayrıntılar → Proxy'ler** bölümüne gidin. **Web proxy'sini (HTTP)** ve **Güvenli web proxy'sini (HTTPS)** kapatıp **Tamam** düğmesine basın.

## Her şey yolunda mı

Android uygulamasında **Daha fazla** bölümünü, ardından **Yardım**'ı açın ve ilk satır olan **Her şey yolunda mı**'ya dokunun. Aynı satır, bağlantı başarısız olduktan sonra **Başka yollar** altında da görünür.

1. **Denetle**'ye dokunun.
2. Birkaç saniye bekleyin. Uygulama interneti, telefon ayarlarını, sunucu listelerini ve VPN'i denetler; önce neyi düzeltmeniz gerektiğini söyler.
3. Her satırda bir durum ve uygulamanın yardımcı olabildiği yerde bir düğme görünür. En altta önce ne yapmanız gerektiğini söyleyen kısa bir satır vardır.
4. Projeye yazmak isterseniz **Raporu kopyala**'ya dokunun. Metinde adres, ağ adı, site veya uygulama adı yoktur.

Adresinizi gizli tuttuğunuzda veya çift koruma kullandığınızda, izin vermediğiniz sürece doğrudan ağ denetimi atlanır.

## İnsanlara danışın

1. Bilgisayarda hata kartında, bağlantı denetiminde veya **Nasıl çalışır** bölümünde **Olmadı mı? Bize yazın** düğmesine basın. Android telefonda **Henüz bağlanamadık** kartında veya **Daha fazla** bölümünde **Olmadı mı? Bize yazın** düğmesine dokunun.
2. Neyi açmak istediğinizi ve ne olduğunu yazın. Parola, anahtar ve özel adresleri eklemeyin. Notunuzun altındaki hazır metni okuyun.
3. **Kopyala ve Telegram’ı aç** (GitHub hesabı gerekmez) veya **Kopyala ve GitHub’ı aç** seçeneğini seçin, ardından metni sohbete veya yeni bir tartışmaya yapıştırın. İkisi de şu anda engelliyse **Yalnızca kopyala** seçeneğini seçip sonra gönderin. Uygulama kendi başına hiçbir şey göndermez.

## İşe yaramadıysa

- **Sistem uygulamayı açmanıza izin vermiyor.** [Uygulamayı güvenle nasıl açacağınıza](../program/download-warnings.md#if-your-system-warns-about-a-download) bakın.
- **Bağlandı ama hiçbir şey açılmıyor.** [Sırasıyla beş neden](connected-but-nothing-opens.tr.md).
- **Başka bir VPN engel oluyor.** [Kapatın veya kaldırın](turn-off-vpn.tr.md).
- **VPN ücreti kesildi mi?** [Nasıl iptal edilir](cancel-vpn-subscription.tr.md).
- **Proxy sayısı az.** [Çalışan ücretsiz proxy bulun](find-free-proxies.tr.md) sayfasına bakın.
- **Telefondaki uygulama çalışmıyor.** [Android](phone-android.tr.md#işe-yaramadıysa) veya [iPhone](phone-iphone.tr.md#işe-yaramadıysa) sayfasına bakın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
