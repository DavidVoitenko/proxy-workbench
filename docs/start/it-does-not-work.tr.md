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

Bilgisayarda soldan **İnternet** bölümünü seçip büyük yazıya bakın: ne olduğunu söyler. Android telefonda [Her şey yolunda mı](#her-şey-yolunda-mı) ile başlayın. Solda **İnternet** yok mu? [İndirme sayfasından](https://proxyworkbench.com/download.tr.html) 4.0.0 veya daha yeni bir sürüm indirin.

**Size gereken düğme: Yeniden deneyin**

<!-- help-tree: written by packaging/help_tree.py -->
<a id="tree"></a>

## Üç soru, tek adım

**Hangi cihaz?**

<a id="computer"></a>

<details markdown="1">
<summary>Bilgisayar</summary>

**Ne görüyorsunuz?**

<a id="off"></a>

<details markdown="1">
<summary>Bağlı değil</summary>

Büyük yuvarlak düğmeye basın.<br>[Engelli siteleri tek düğmeyle açın](connect.tr.md)

</details>

<a id="search"></a>

<details markdown="1">
<summary>Üç dakikadan uzun süredir Sunucu aranıyor</summary>

Durdurmak için düğmeye, ardından yeniden başlatmak için tekrar basın.<br>[Engelli siteleri tek düğmeyle açın](connect.tr.md)

</details>

<a id="not-yet"></a>

<details markdown="1">
<summary>Henüz olmadı</summary>

**Hangi ağ?**

- **Evde veya mobil internette**<br>Telefonun erişim noktasını açın, bilgisayarın Wi‑Fi listesinden seçin ve yeniden deneyin.<br>[Engelli siteleri tek düğmeyle açın](connect.tr.md)
- **Otelde, kafede veya havalimanında**<br>Bu ağ önce oturum açmanızı veya ödeme yapmanızı istiyor. “Oturum açma sayfasını aç”a basın: ardından arama kendiliğinden devam eder.<br>[Otel, kafe veya havalimanı Wi-Fi ağı](hotel-wifi.tr.md)
- **İşte veya okulda**<br>İş veya okul bilgisayarında yöneticiye sorun. Kendi cihazınızda mobil internete geçin.<br>[Bir site okul veya üniversite ağında engelli](school-or-university-block.tr.md)
- **Burada yalnızca bazı siteler açılıyor**<br>Bu ağda şu anda yalnızca izin verilen siteler açılıyor. Evdeki Wi-Fi gibi başka bir ağı veya bu kısıtlamalara uygun bir anahtarı deneyin.<br>[Yalnızca izin verilen siteler açılıyor](allowed-sites-only.tr.md)

</details>

<a id="offline"></a>

<details markdown="1">
<summary>İnternet yok</summary>

**Hangi ağ?**

- **Evde veya mobil internette**<br>İnternet yok. Wi-Fi’yi veya kabloyu denetleyip yeniden deneyin.<br>[Bağlandı ama hiçbir şey açılmıyor](connected-but-nothing-opens.tr.md)
- **Otelde, kafede veya havalimanında**<br>Bu ağ önce oturum açmanızı veya ödeme yapmanızı istiyor; adresinizi gizlemek için internet kapalı. “Oturum açma sayfasını aç”a basın: yalnızca o sayfa açılır, ardından uygulama kendiliğinden devam eder.<br>[Otel, kafe veya havalimanı Wi-Fi ağı](hotel-wifi.tr.md)
- **İşte veya okulda**<br>İş veya okul bilgisayarında yöneticiye sorun. Kendi cihazınızda mobil internete geçin.<br>[Bir site okul veya üniversite ağında engelli](school-or-university-block.tr.md)

</details>

<a id="weak"></a>

<details markdown="1">
<summary>Zayıf bağlantı</summary>

Bir şey yapmanız gerekmez: uygulama başka bir sunucu seçiyor<br>[Hızı ve adresi kontrol edin](check-connection.tr.md)

</details>

<a id="bare"></a>

<details markdown="1">
<summary>Açık, sunucusuz</summary>

Bir sunucu üzerinden bağlanın<br>[Bağlandı ama hiçbir şey açılmıyor](connected-but-nothing-opens.tr.md)

</details>

<a id="site"></a>

<details markdown="1">
<summary>Bir site açılmıyor mu?</summary>

Bağlantı zaten açık. Sitenin sayfasını yenileyin.<br>[Bir site veya mesajlaşma uygulaması açılmıyor](site-does-not-open.tr.md)

</details>

<a id="nothing"></a>

<details markdown="1">
<summary>Bağlandı ama hiçbir şey açılmıyor</summary>

Başka bir sunucu seçin. Yine hiçbir şey açılmazsa “Bağlantıyı kes”e basın; internet bağlantınızı, tarih ve saati ve başka bir VPN’in açık olup olmadığını kontrol edin.<br>[Bağlandı ama hiçbir şey açılmıyor](connected-but-nothing-opens.tr.md)

</details>

<a id="proxy"></a>

<details markdown="1">
<summary>Sunucunuz yanıt vermiyor.</summary>

Bu proxy yanıt vermiyor. Adresi ve bağlantı noktasını denetleyin veya satıcıya sorun.<br>[Kendi proxy'm üzerinden bağlanın](own-proxy.tr.md)

</details>

<a id="after-vpn"></a>

<details markdown="1">
<summary>VPN sonrası interneti düzelt</summary>

Bir VPN’i kapattınız ama siteler açılmıyor mu? Bu bilgisayardaki ayarları hiçbir şeyi değiştirmeden ve site açmadan inceleyin. Uygulama adları ipucudur, neden farklı olabilir.<br>[VPN sonrası interneti düzelt](fix-internet.tr.md)<br>[İnternet tamamen kesildi](#gone)

</details>

<a id="start"></a>

<details markdown="1">
<summary>Sistem uygulamayı açmanıza izin vermiyor.</summary>

[Uygulamayı güvenle nasıl açacağınıza](../program/download-warnings.md#if-your-system-warns-about-a-download) bakın.

</details>

[Uygulamanın tüm mesajları](messages.tr.md#computer)

</details>

<a id="android"></a>

<details markdown="1">
<summary>Android telefon</summary>

**Ne görüyorsunuz?**

[Her şey yolunda mı](#health)

<a id="android-blocked"></a>

<details markdown="1">
<summary>İnternet çalışıyor ama bu ağ denediğimiz her şeyi engelliyor. En çok başka bir ağ işe yarar.</summary>

**Hangi ağ?**

- **Evde veya mobil internette**<br>Başka ağ seç<br>[Engelli siteleri Android telefonda açın](phone-android.tr.md)
- **Otelde, kafede veya havalimanında**<br>Bu ağ önce kendi sayfasında oturum açmanızı istiyor. Ardından arama kendiliğinden başlar.<br>[Otel, kafe veya havalimanı Wi-Fi ağı](hotel-wifi.tr.md)
- **İşte veya okulda**<br>İş veya okul bilgisayarında yöneticiye sorun. Kendi cihazınızda mobil internete geçin.<br>[Bir site okul veya üniversite ağında engelli](school-or-university-block.tr.md)
- **Burada yalnızca bazı siteler açılıyor**<br>Bu ağda şu an yalnızca izin verilen siteler açılıyor. Mobil veride uçak modunu bir kez açıp kapatmak işe yarayabilir.<br>[Yalnızca izin verilen siteler açılıyor](allowed-sites-only.tr.md)

</details>

<a id="android-offline"></a>

<details markdown="1">
<summary>Ağ var ama internet yanıt vermiyor. Yönlendiriciyi veya bakiyenizi kontrol edin ya da başka bir ağ seçin.</summary>

İnternet yok. Wi-Fi’yi, mobil veriyi veya bakiyenizi denetleyip yeniden deneyin.<br>[Bağlandı ama hiçbir şey açılmıyor](connected-but-nothing-opens.tr.md)

</details>

<a id="android-country"></a>

<details markdown="1">
<summary>Bu ülkedeki hiçbir sunucu şu an yanıt vermiyor. Daha sonra deneyin veya “Diğer yollar” altından “En hızlı ülkeyi kullan”ı seçin.</summary>

En hızlı ülkeyi kullan<br>[Ülke seçin](choose-country.tr.md)

</details>

<a id="android-vpn"></a>

<details markdown="1">
<summary>Başka bir VPN açık ve bu uygulamayı engelliyor.</summary>

VPN ayarlarını aç<br>[Herhangi bir VPN nasıl kapatılır veya kaldırılır](turn-off-vpn.tr.md)

</details>

<a id="android-permission"></a>

<details markdown="1">
<summary>Android, VPN için izninizi bekliyor. Açılan pencerede onaylayın.</summary>

Android VPN iznini almadı. Düğmeye yeniden dokunup Android penceresinde izin verin.<br>[Workbench VPN Android’de hangi izinleri ister?](android-permissions.tr.md)

</details>

<a id="android-site"></a>

<details markdown="1">
<summary>Bir site açılmıyor mu?</summary>

Bağlantı zaten açık. Sitenin sayfasını yenileyin.<br>[Bir site veya mesajlaşma uygulaması açılmıyor](site-does-not-open.tr.md)

</details>

[Uygulamanın tüm mesajları](messages.tr.md#android)

</details>

<a id="iphone"></a>

<details markdown="1">
<summary>iPhone ve Apple TV</summary>

**iPhone / iPad**. sing-box’ta seçili profili ve VPN anahtarını kontrol edin. Kestirme çalışmazsa VPN’i oradan açın. Sunucu listesini yenileyin, başka bir ülke deneyin ve tekrar kontrol edin. [Ek ayarlar nasıl kullanılır?](iphone-auto-switch.tr.md) · [Uygulama ve App Store olmadan](iphone-built-in-vpn.tr.md)

</details>

<a id="tv"></a>

<details markdown="1">
<summary>TV ve oyun konsolu</summary>

- [TV, oyun konsolu veya yönlendirici](tv-console-router.tr.md)
- [Android TV, Google TV, TV kutuları, Apple TV, Samsung ve LG](android-tv.tr.md)
- [Fire TV Stick: VPN uygulamamızı yükleyin](fire-tv.tr.md)
- [PlayStation: VPN ile PS5 ve PS4](playstation.tr.md)
- [VPN ile Xbox: erişim noktası, kablo veya yönlendirici](xbox.tr.md)
- [Nintendo Switch ve Switch 2 ile VPN bağlantısı](nintendo-switch.tr.md)

</details>
<!-- /help-tree -->

## Kendi proxy'niz yanıt vermiyor

1. **Tüm yöntemler ve ayarlar**, ardından **Deneyimli kullanıcılar için** ve **Sunucularım** düğmelerine basın.
2. **Hepsini denetle** düğmesine basın. Çalışan bir proxy'nin veya sunucunun yanında örneğin **84 ms** gibi bir süre görünür.
3. Hepsinde **Çalışmıyor** mu yazıyor? Satıcıdan başka bir proxy isteyin. Ya da hepsini kaldırıp **İnternet** bölümüne dönün ve **Bağlan** düğmesine basın: uygulama ücretsiz sunucuları arar.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Denetimden sonra sunucu listesi; yanıt süreleri ve Çalışmıyor işareti -->

<a id="gone"></a>

<a id="internet-tamamen-kesildi"></a>
## İnternet tamamen kesildi

Bu kısmın fotoğrafını şimdi çekin: internet yokken bu sayfayı açamazsınız.

1. Proxy Workbench'i başlatıp **İnternet** bölümünü seçin. Bilgisayarın ağ ayarlarının geri gelmediğini mi söylüyor? **Ayrıntılar**, ardından **Ayarları geri yükle** düğmesine basın. Büyük düğmede **Bağlantıyı kes** yazıyorsa ona basın.
2. Uygulama başlamıyor mu? Proxy'yi elle kapatın.
   - **Windows:** **Ayarlar → Ağ ve İnternet → Proxy** bölümünü açın ve **El ile proxy kurulumu**'nu bulun. Windows 11'de **Proxy sunucusu kullan** seçeneğinin yanındaki düğmeye basın, anahtarı kapatın ve **Kaydet** düğmesine basın. Windows 10'da **Proxy sunucusu kullan** seçeneğini kapatın.
   - **Mac:** **Sistem Ayarları → Ağ** bölümünü açın, bağlantınızı seçin ve **Ayrıntılar → Proxy'ler** bölümüne gidin. **Web proxy'sini (HTTP)** ve **Güvenli web proxy'sini (HTTPS)** kapatıp **Tamam** düğmesine basın.

<a id="health"></a>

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
