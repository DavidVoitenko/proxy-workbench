---
layout: guide
lang: tr
title: "iPhone Ana Ekranı’nda Proxy Workbench"
description: "Safari’den simgeyi ekleyin, ülke profilini içe aktarın ve kestirmeyle bağlanın. Sitelerin gördüğü ülkeyi kontrol edip son sonucu çevrimdışı saklayın."
entrance: open
order: 14.06
---

# iPhone Ana Ekranı’nda Proxy Workbench

[English](iphone-home-screen.md)

iPhone veya iPad’de Safari ile [Proxy Workbench](https://proxyworkbench.com/my.tr.html) sayfasını açın. **Paylaş → Ana Ekran’a Ekle** yolunu izleyin. **Web Uygulaması Olarak Aç** seçeneği görünüyorsa açık bırakın. **Ekle** düğmesine dokunun. İnternete bağlıyken yeni simgeden sayfayı açın.

Sunucuları biz bulur, kontrol eder ve güncelleriz. VPN’i [SagerNet ve projeye katkıda bulunan diğer geliştiricilerin hazırladığı sing-box uygulaması](https://github.com/SagerNet/sing-box-for-apple) açar. Uygulama [GPL 3 veya sonraki bir sürümle lisanslanmıştır](https://github.com/SagerNet/sing-box-for-apple/blob/main/LICENSE). Ücretsiz sunucuları tanımadığınız kişiler yönetir ve ziyaret ettiğiniz siteleri görebilirler. Parola girmeyin ve bankacılık işlemi yapmayın.

## İlk bağlantı

1. Önce **Ayarla**, ardından [**sing-box uygulamasını App Store’dan yükle**](https://apps.apple.com/app/id6785326793) düğmesine dokunun. Uygulama zaten yüklüyse yükleme adımını atlayın.
2. **Tüm ülkeler** seçili kalsın veya **Ülke seç** düğmesine dokunun. Önce **sing-box uygulamasına ekle**, ardından **Aç** düğmesine dokunun ve içe aktarmayı onaylayın. sing-box’ta **Import**, ardından **Create** düğmesine dokunun.
3. İlk seferde sing-box’ta **Install Network Extension**, ardından **İzin Ver** düğmesine dokunun ve iPhone parolanızı girin. Yeni profili seçin ve ▶︎ düğmesine dokunun. Kurulum sayfasında **VPN’i kontrol et** düğmesine dokunun.

Belirli siteler için farklı ülkeler seçmek veya reklamları engellemek ister misiniz? 2. adımda **Tüm ülkeler** seçili kalsın. **Ek ayarlı profil** kutusunu işaretleyin. Bu seçenek başlangıçta kapalıdır. Sayfa GitHub’daki listeyi kontrol eder. Profil yoksa standart profil seçili kalır. Standart profile dönmek için işareti kaldırın. sing-box’ta [Groups](iphone-auto-switch.tr.md) bölümünü açın. İki profili de eklediyseniz sing-box’tan standart profile dönebilirsiniz.

## Büyük düğmeyle bağlanma

1. **Kestirmeler** uygulamasında **+** simgesine dokunun ve **sing-box** araması yapın. **Start sing-box** eylemini ekleyip az önce kullandığınız Proxy Workbench profilini seçin.
2. Kestirmeye **Proxy Workbench** adını verin. Kestirmeler’de çalıştırın ve sing-box’ta bağlantıyı kontrol edin.
3. Web uygulamamızda **Tek dokunuşla bağlan** bölümünü açıp **Proxy Workbench kestirmemi kullan** seçeneğini etkinleştirin. Artık **Bağlan** düğmesi [bu kestirmeyi çalıştırır](https://support.apple.com/en-us/guide/shortcuts/apd624386f42/ios). iOS onay isteyebilir. **Ayarla** düğmesini geri getirmek için seçeneği kapatın. Bağlantıyı sing-box’tan kesin.

[Start sing-box](https://github.com/SagerNet/sing-box-for-apple/blob/main/IntentsExtension/ServiceIntents.swift) eylemi iOS 16 ve sonraki sürümler için tasarlanmıştır. Kullanabileceğiniz eylemler uygulama ve iOS sürümüne göre değişir. Bu eylem yoksa iOS 16.4 ve sonraki sürümlerde Apple’ın [VPN’i Ayarla](https://support.apple.com/en-us/101583) eylemini deneyin. **Bağlan** seçeneğini ve **sing-box** VPN yapılandırmasını seçin. Yapılandırma listede yoksa sing-box’tan bağlanın. İçe aktarma bağlantısı yalnızca profil ekler.

Ülkeyi değiştirmek için yeni profili ekleyin ve sing-box’ta seçin. Kestirmede belirli bir profil seçiliyse orada da yeni profili seçin.

## Kontrol sonucu ne anlama gelir?

**VPN’i kontrol et** düğmesine dokunduğunuzda sayfa, Cloudflare’a IP adresinizin hangi ülkede göründüğünü sorar. Bu ülkeyi kendi ülkenizle karşılaştırın. Sayfayı kapatmadan tekrar kontrol ederseniz iki adres de karşılaştırılır. Sonuç yalnızca bir ipucudur. VPN kendi ülkenizdeki bir sunucuyu kullanabilir. Bir proxy de adresinizi değiştirebilir. VPN’in açık olup olmadığını yalnızca iOS ve sing-box doğrulayabilir. Ayrıntılar için [bağlantıyı kontrol edin](https://proxyworkbench.com/vpn-check.tr.html).

Sayfayı eklediğiniz simgeden açın. **Ana Ekran’a Ekle** bölümünde **Çevrimdışı bir kopya sakla** seçeneğini açın ve **Çevrimdışı kullanıma hazır** yazısını bekleyin. Aygıt sayfayı, seçtiğiniz profilin adını, son kontrolde görünen ülkeyi, kontrol zamanını ve herkese açık sunucu sayılarını saklar. IP adresinizi kaydetmez. Kopyayı silmek için seçeneği kapatın. Safari ve Ana Ekran simgesi ayrı ayarlar saklayabilir. Çevrimdışıyken yalnızca son kontrolün sonuçlarını görürsünüz.

## Çalışmıyor mu?

- **Ülke aynı mı?** Sunucu kendi ülkenizde olabilir. sing-box’ta profili ve VPN anahtarını kontrol edin. Başka bir ülke seçip **VPN’i kontrol et** düğmesine tekrar dokunun.
- **İnternet yok mu?** Bir Wi-Fi ağına bağlanın veya hücresel veriyi açın ve **VPN’i kontrol et** düğmesine dokunun.
- **Liste bir günden eski mi?** **Listeyi güncelle** düğmesine dokunun ve sing-box’ta profili yenileyin.

1. İçe aktarma başarısız olursa **Çalışmıyor mu?** bölümünü açın ve adresi sing-box’ta yeni bir uzak profile yapıştırın. Profile **Proxy Workbench** adını verin.
2. Kestirme çalışmazsa adını ve profilini kontrol edin. VPN’i sing-box’tan açmayı deneyin.
3. Ülke listesini yenileyip başka bir profil deneyin. [Bilgisayarsız iPhone VPN kurulumu](iphone-without-computer.tr.md) kılavuzuna bakın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
