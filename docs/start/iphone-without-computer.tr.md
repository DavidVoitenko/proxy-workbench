---
layout: guide
lang: tr
title: "iPhone’da bilgisayarsız ücretsiz VPN"
description: "Ücretsiz bir App Store uygulamasına açık sunucu listemizi tek dokunuşla ekleyin ve iPhone ya da iPad’de engelli siteleri açın."
entrance: open
order: 14
---

# iPhone’da bilgisayarsız ücretsiz VPN

[English](iphone-without-computer.md)

App Store’da kendi uygulamamız yok. Ücretsiz sing-box uygulamasını yükleyip profilimizi ekleyin veya yerleşik VPN’i kullanın. Herkese açık sunucuları başkaları işletir; onlardan biz sorumlu değiliz.

[sing-box · Ek ayarlı profil](iphone-auto-switch.tr.md) · [Uygulama ve App Store olmadan](iphone-built-in-vpn.tr.md) · [Proxy Workbench’i Ana Ekran’a ekle](iphone-home-screen.tr.md)

## sing-box

Safari’de [iPhone için VPN sayfasını](https://proxyworkbench.com/iphone.tr.html) açın.

1. **sing-box uygulamasını App Store’dan yükle** düğmesine dokunun. Uygulama zaten yüklüyse sonraki adıma geçin.
2. **Tüm ülkeler** seçili kalsın veya **Ülke seç** düğmesine dokunun. Önce **sing-box uygulamasına ekle**, ardından **Aç** düğmesine dokunun ve içe aktarmayı onaylayın. sing-box’ta **Import**, ardından **Create** düğmesine dokunun.
3. İlk seferde sing-box’ta **Install Network Extension**, ardından **İzin Ver** düğmesine dokunun ve iPhone parolanızı girin. Yeni profili seçin ve ▶︎ düğmesine dokunun. Kurulum sayfasında **VPN’i kontrol et** düğmesine dokunun.

Durdurmak için sing-box’ta VPN’i kapatın. Yeniden bağlanırsa VPN ayarlarında İsteğe Bağlı Bağlan seçeneğini kapatın.

[iPhone’unuz: size uyan tek yol](iphone.tr.md) · [Tablet için VPN: Android ve iPad](tablet.tr.md)

Bu sunucuları tanımadığınız kişiler işletir ve hangi siteleri açtığınızı görebilir. Bu sunucular üzerinden parola girmeyin ve bankanızı açmayın.

## Hiddify ile kurulum

1. [App Store](https://apps.apple.com/app/id6596777532)’dan **Hiddify Proxy & VPN** uygulamasını yükleyin (geliştirici: Holistic Resilience). Uygulama ücretsizdir; iOS veya iPadOS 15.5 ya da daha yeni bir sürüm gerekir.
2. Hiddify’ı açın. İlk açılışta **Bölge** (Region) altında şu an bulunduğunuz ülkeyi, listede yoksa **Diğer** (Other) seçeneğini seçin ve **Başlat** (Start) düğmesine dokunun.
3. iPhone’da [sunucular sayfasını](https://proxyworkbench.com/servers.tr.html) açın ve **Ülkeler** tablosuna kadar aşağı kaydırın. Kendi ülkeniz dışındaki herhangi bir ülkenin satırında **Hiddify** bağlantısına dokunun ve uygulamanın açılmasına izin verin.
4. Hiddify **Profil ekle?** (Add profile?) diye sorar. **Tamam** (OK) düğmesine dokunun ve liste eklenene kadar bekleyin.
5. Büyük yuvarlak **Bağlanmak için dokunun** (Tap to connect) düğmesine basın. Hiddify en hızlı sunucuyu kendi seçer.
6. iPhone VPN yapılandırması için onay ister: **İzin Ver** düğmesine dokunun, ardından iPhone parolanızı girin. Bunu yalnızca bir kez yaparsınız.
7. **Bağlı** (Connected) yazısını bekleyin ve daha önce açılmayan siteyi açın.

VPN’i kapatmak için aynı büyük düğmeye dokunun. Ücretsiz sunucular uzun süre dayanmaz. Siteler açılmamaya başlarsa profil kartındaki çift oklu düğmeye dokunun; Hiddify güncel listeyi alır.

## Hiddify App Store’unuzda yoksa

Uygulamaların bulunabilirliği Apple hesabınızın ülkesine bağlıdır. Hiddify yoksa **Karing** kullanın (geliştirici: Supernova Nebula LLC, ücretsiz, iOS veya iPadOS 15.0 ya da daha yenisi).

1. App Store’dan [Karing](https://apps.apple.com/app/id6472431552)’i yükleyin. Ardından [sunucular sayfasını](https://proxyworkbench.com/servers.tr.html) açın ve istediğiniz ülkenin satırında **Bağlantıyı kopyalayın** düğmesine dokunun.
2. Karing’i açın ve **Kabul Et ve Devam Et** (Accept & Continue) düğmesine dokunun. Dilinizi seçin ve sağ üstteki **Sonraki** (Next) düğmesine dokunun. **Ülke veya Bölge** (Country Or Region) altında şu an bulunduğunuz yeri seçin. Ardından başka bir şey değiştirmeden **Sonraki**, son ekranda ise **Bitti** (Done) düğmesine dokunun. Liste ekleme menüsü kendiliğinden açılır.
3. **Panodan İçe Aktar** (Import From Clipboard) seçeneğine dokunun ve iPhone sorarsa yapıştırmaya izin verin.
4. **Profil Bağlantısı Ekle** (Add Profile Link) ekranında adres zaten doludur. **Açıklama** (Remark) alanı boşsa oraya istediğiniz bir ad yazın. Sağ üstteki onay işaretine dokunun, **Başarıyla eklendi** (Added successfully) yazısını bekleyin ve **Tamam** (Ok) düğmesine dokunun.
5. Ana ekrana dönmek için sol üstteki oka, ardından alttaki kırmızı kalkanlı yuvarlak düğmeye dokunun. iPhone VPN yapılandırması için onay ister: **İzin Ver** düğmesine dokunun ve iPhone parolanızı girin.
6. Kalkan yeşile döndüğünde daha önce açılmayan siteyi açın.

VPN’i kapatmak için aynı kalkana dokunun. Karing listeyi 12 saatte bir kendi günceller.

## İşe yaramadıysa

- **Sunucular sayfasındaki Hiddify bağlantısı hiçbir şey açmıyor.** Aynı satırdaki **Bağlantıyı kopyalayın** düğmesine dokunun. Sonra Hiddify’da sağ üstteki **+** işaretine ve **Pano** (Clipboard) seçeneğine dokunun. iPhone sorarsa yapıştırmaya izin verin.
- **Uygulama profilin eklenemediğini söylüyor.** Sunucular sayfasında **Bağlantıyı kopyalayın** düğmesinin yanında, aynı listeyi başka bir adreste sunan **ayna** bağlantısı vardır. Parmağınızı üzerine basılı tutun, bağlantıyı kopyalayın ve bunun yerine uygulamaya bu bağlantıyı ekleyin.
- **Bağlantı bir türlü kurulmuyor ya da eskiden çalışıyordu, şimdi durdu.** Listenizdeki ücretsiz sunucular kapanmış olabilir; güncel bir liste alın. Hiddify’da profil kartındaki çift oklu düğmeye dokunun. Karing’de **Profillerim** (My Profiles) bölümünü açın ve oklu bulut simgesine dokunun. Değişiklik yok mu? Başka bir ülkenin bağlantısını kopyalayıp aynı şekilde ekleyin. Karing’de bunun için **Açıklama** (Remark) alanına başka bir ad yazın.
- **Bağlı ama bir site açılmıyor.** Başka bir sunucuyu kendiniz seçin. Hiddify’da büyük düğmenin altındaki sunucu kartına dokunun. Karing’de en alttaki sunucu satırına dokunun.
- **App Store’unuzda ne Hiddify ne de Karing var.** Bulunabilirlik Apple hesabınızın ülkesine bağlıdır. Bir bilgisayara erişiminiz varsa, hiç uygulama kullanmayan yöntem de dahil olmak üzere [bilgisayarla üç yöntemi](phone-iphone.tr.md) deneyin.
- **Uygulama para istiyor.** Hem Hiddify Proxy & VPN hem de Karing ücretsizdir. App Store’daki geliştirici adını kontrol edin (Hiddify için Holistic Resilience, Karing için Supernova Nebula LLC); benzer görünümlü sahte uygulamalar var.

Ayrıca bakın: [otomatik geçişli VPN profili](iphone-auto-switch.tr.md) · [beş ücretsiz uygulama tablosu](iphone-apps.tr.md) · [eski iPhone rehberi](iphone-old.tr.md) · [iOS güncellemesinden sonra yardım](iphone-after-update.tr.md).

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
