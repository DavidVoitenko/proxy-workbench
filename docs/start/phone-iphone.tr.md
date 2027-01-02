---
layout: guide
lang: tr
title: "iPhone'u bağlayın: üç yol"
description: "sing-box kullanın, kendi IKEv2 sunucunuza bağlanın veya ev Wi-Fi ağını tek bir profille ayarlayın."
entrance: open
order: 3
---

# iPhone'u bağlayın: üç yol

[English](phone-iphone.md)

Bir iPhone veya iPad ayarlamak için Proxy Workbench'te **Telefon ve diğer cihazlar → iPhone ve Apple TV** bölümünü açın. sing-box için yalnızca internet erişimi gerekir. Özel bir profil aktarmak için iki cihazı da aynı ev ağına bağlayın. Ücretli Apple Developer üyeliği gerekmez.

Bilgisayarınız yok mu? [iPhone’da bilgisayarsız ücretsiz VPN kurun](iphone-without-computer.tr.md). Hangi yöntemin uygun olduğundan emin değil misiniz? [Üç kısa soruyu yanıtlayın](iphone.tr.md).

**Önce bilgisayarda:** Proxy Workbench'i açın, **İnternet** bölümünü seçin, **Tüm yöntemler ve ayarlar**, ardından **Telefon, TV, oyun konsolu veya yönlendirici bağlayın** ve **iPhone ve Apple TV** seçeneklerine basın. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | Gerekenler | Ev dışındayken çalışır mı? |
| --- | --- | --- |
| [sing-box](#1-ücretsiz-sunucularla) | Ücretsiz bir uygulama | Evet, liste internet üzerinden güncellenir |
| [Yerleşik VPN](iphone-built-in-vpn.tr.md) | Kendi IKEv2 sunucunuz | Evet |
| [Evdeki Wi-Fi ağı](#2-uygulamasız-bu-wi-fide) | Açık kalacak bir bilgisayar | Hayır |
| [Kendi proxy'mle](#3-kendi-proxym) | Satın aldığınız bir proxy | Evet |

## 1. Ücretsiz sunucularla

sing-box seçeneğini kullanın. [Ücretsiz uygulamayı](https://apps.apple.com/app/sing-box-mt/id6785326793) yükleyin, açın, **Install Network Extension**, ardından **Allow** seçeneğine dokunup iPhone parolanızı girin. Sonra **New Profile** → **Scan QR Code** yolunu izleyip bilgisayardaki kodu tarayın ve **Create** seçeneğine dokunun. Otomatik güncelleme zaten açıktır. VPN'i başlatmak için ▶︎ simgesine dokunun. iPhone Kamera uygulaması da bu kodu okuyabilir. Tarayıcı kullanılamıyorsa [profili telefondan ekleyin](iphone-auto-switch.tr.md). [Profil sunucuları otomatik değiştirir](iphone-auto-switch.tr.md) ve bilgisayardan uzaktayken bile güncellenir.

macOS 13 veya daha yeni sürüm kullanan bir Mac'te [macOS için sing-box](https://sing-box.sagernet.org/en/docs/clients/apple/) yükleyin. Proxy Workbench'te **Bağlantıyı kopyala** düğmesine basın. sing-box'ta bir Remote profili oluşturun, bağlantıyı yapıştırın, kaydedin ve VPN'i açın. Profili bir iPhone veya iPad'den [Apple TV](apple-tv.tr.md)'ye aktarabilirsiniz.

[Kendi IKEv2 sunucunuz](iphone-built-in-vpn.tr.md) varsa **Yerleşik VPN** seçeneğini belirleyin. Profili yükledikten sonra bilgisayar veya ek uygulama olmadan bağlanabilirsiniz. [Kestirmeler ile hızlı başlatmayı ayarlayın](iphone-auto-vpn.tr.md).

### Başka bir uygulama için bu bilgisayardan bir liste

1. Bilgisayarda **Ücretsiz sunucularla** seçeneğine basıp **Sunucu bulun ve kodu gösterin** düğmesine basın. Bilgisayar ücretsiz sunucuları arayıp denetler ve bir kod gösterir.
2. iPhone kamerasını koda tutup sayfayı açın. Safari bağlantının gizli olmadığını söyler. Bu beklenen bir durumdur; sayfa kendi bilgisayarınızdadır. **Ayrıntıları Göster**, ardından **bu web sitesini ziyaret et** seçeneğine dokunun.
3. Sayfa bilgileri kendisi doldurur. Yalnızca kod sorarsa bilgisayardaki kodu yazıp **Al** düğmesine dokunun.
4. Uygulamanın adıyla başlayan **… uygulamasını yükle** düğmesine dokunup App Store'dan indirin.
5. Sayfaya geri dönün ve aynı adla başlayan **… uygulamasına ekle** düğmesine dokunun.
6. Uygulamada bağlantıyı açın. iPhone VPN ayarına izin isteyince **İzin ver** düğmesine dokunun.
7. Daha önce açılmayan siteyi açın.

<img src="../assets/screenshots/open/phone-qr.webp" alt="Bilgisayarda iPhone için bir kod görünüyor" width="440">

Bilgisayar açıkken ve ikisi aynı Wi-Fi ağındayken telefondaki liste yenilenir. Ev dışındayken telefon son listeyi kullanır; ücretsiz sunucular çabuk bozulur.

Bu sunucuları yabancılar işletir ve hangi siteleri açtığınızı görebilirler. Bu sunucular üzerinden parola yazmayın veya bankanızı açmayın.

## 2. Uygulamasız, bu Wi-Fi'de

### Tek bir profil yükleyin

1. Bilgisayarı tüm siteler için bir sunucu üzerinden bağlayın. Bu yöntemi yalnızca kendi ağınızda kullanın. iPhone veya iPad'i aynı ev Wi-Fi ağına bağlayın. Pencerede **Evdeki Wi-Fi ağı** seçeneğini belirleyin.
2. Ağ adını ve WPA2 veya WPA3 parolasını eksiksiz girin. **QR kodunu göster** düğmesine basın. Profil parolayı içerir. Proxy Workbench parolayı bilgisayarda kaydetmez.
3. Kodu Safari'de açmak için kamerayı kullanın. Parolaya erişim verdiğinden kodu gizli tutun. Bağlantı beş dakika içinde tek bir indirmeye izin verir. Safari sertifika konusunda uyarırsa adresi ve SHA-256 parmak izini bilgisayar ekranındakilerle karşılaştırın. Farklılarsa veya denetleyemiyorsanız iptal edin.
4. İndirmeye izin verin. Sekiz dakika içinde Ayarlar → Profil İndirildi bölümüne gidin, ağ adını denetleyip Yükle'ye dokunun. Wi-Fi ayarlarında Proxy'yi Yapılandır seçeneğinin Otomatik olduğunu kontrol edin. Safari'de bir site açın. Bilgisayarda cihaz listesini görmek için **Telefon ve diğer cihazlar** penceresini kapatıp yeniden açın.

Bilgisayar kapalıyken Safari'deki siteler normalde bekler veya hata gösterir. Proxy çalışmazsa doğrudan erişime izin vermek için kutuyu işaretleyebilirsiniz. Bu durumda siteler adresinizi görebilir. Daha sonra bilgisayarda korumayı değiştirseniz bile bu izin cihazda kalır. İptal etmek için kutunun işareti kaldırılmış yeni bir profil yükleyin. Sistem proxy'sini yok sayan uygulamalar yine doğrudan bağlanır. Bu uygulamalar için VPN kullanın.

İndirmeden önce bağlantıyı geri çekmek için **İndirmeyi iptal et** düğmesine basın. Kurulumdan sonra ayarı geri almak için Ayarlar → Genel → VPN ve Cihaz Yönetimi altından profili kaldırın. Wi-Fi ağına yeniden bağlanmanız gerekebilir. Bilgisayardaki **Tüm cihazlarla paylaşımı durdur** düğmesi paylaşımı bitirir ancak yüklü profili cihazda bırakır. Bilgisayarın veya telefonun adresi değişirse yeni bir kod alın.

### Başarısızlıkta doğrudan erişimle elle ayarlayın

1. Bilgisayarda **Bağlan** düğmesine basıp **Bağlandınız** yazısını bekleyin.
2. **Uygulamasız, bu Wi‑Fi üzerinden** seçeneğine basın. Bir kod görürsünüz.
3. iPhone ile kodu tarayın ve sayfadaki **Adresi kopyala** düğmesine dokunun.
4. iPhone'da **Ayarlar → Wi-Fi** bölümünü açın ve ağınızın yanındaki “i” işaretine dokunun.
5. En alttaki **Proxy'yi Yapılandır** seçeneğini açın, **Otomatik**'i seçin, adresi **URL** alanına yapıştırıp **Kaydet** düğmesine dokunun.
6. Sayfaya geri dönüp **Denetle** düğmesine dokunun.

Bu yol Safari'de ve uygulamaların çoğunda çalışır. Aramalar, oyunlar, e-posta ve bazı mesajlaşma uygulamaları bilgisayar üzerinden geçmez. Telegram'ın aynı sayfada kendi düğmesi vardır. Bu, bilgisayardaki Wi-Fi paylaşımını kapatana kadar aynı anda en fazla sekiz cihazda çalışır: sıradaki telefon için **Bir telefon daha** düğmesine basın. Bilgisayar kapalıysa veya yaklaşık bir buçuk dakika bağlantısı yoksa iPhone size haber vermez: doğrudan internete bağlanır ve siteler gerçek adresinizi görür. Bağlantı geri geldiğinde aynı adres yeniden çalışır. Yeni kod ve yeni adres yalnızca yönlendirici bilgisayara başka bir adres verdiyse gerekir.

**İşiniz bitince,** aynı yerde **Kapalı** seçeneğini belirleyin. Yoksa bilgisayar kapandığında siteler yavaş açılır, hiç açılmaz ya da doğrudan açılıp kendi adresinizi görür.

## 3. Kendi proxy'm

1. Bilgisayarda [proxy'nizi ekleyip](own-proxy.tr.md) bağlanın.
2. **Tüm yöntemler ve ayarlar**, ardından **Telefon, TV, oyun konsolu veya yönlendirici bağlayın**, **iPhone ve Apple TV** ve **Kendi sunucumla** seçeneklerine basın. Bir kod görürsünüz.
3. iPhone'da bu bilgisayardan alınan liste altındaki 2–7. adımları uygulayın.

Bundan sonra telefon bilgisayar olmadan çalışır. Kod proxy'nize erişim verir; yabancılara göstermeyin. [Kendi sunucunuzun](i-have-a-key.tr.md) bağlantısını da aynı şekilde telefona aktarabilirsiniz.

<a id="işe-yaramadıysa"></a>

## İşe yaramadıysa

- **Sayfa telefonda açılmıyor.** Telefonun aynı Wi-Fi ağında olduğunu denetleyin. Misafir ağı cihazların birbirine bağlanmasını engelleyebilir.
- **App Store’da uygulama yok.** Seçim, hesabınızın ülkesine bağlıdır. Bilgisayarda **Başka bir uygulama seçin** düğmesine basın.
- **Uygulama hemen para istiyor.** Geliştiricinin adını sayfadaki adla karşılaştırın; benzer adla sahte uygulamalar olabilir. Güvenilir uygulamaların bazıları da ücretlidir, bu yüzden başka birini seçin.
- **Telefon bağlı ama siteler açılmıyor.** Kodu yeniden gösterip yeni bir liste aktarın veya ikinci yolu deneyin.
- **Kendi proxy'niz uyumlu değil.** Bilgisayar nedenini söyler. **Başka bir uygulama seçin** düğmesine basın.
- **Bilgisayarınız yok.** [Bilgisayarsız ücretsiz VPN kurma rehberini](iphone-without-computer.tr.md) kullanın. Kendi proxy'nizle üçüncü yöntem için yakındaki birinin bilgisayarı bir kez yeterlidir.

Bu uygulamaları başkaları yapar; bu proje onları denetlemez.

Ayrıca bakın: [tek dosyada şifreli DNS ve Wi-Fi proxy’si](iphone-dns-proxy.tr.md) · [bilgisayarsız beş ücretsiz uygulama](iphone-apps.tr.md).

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
