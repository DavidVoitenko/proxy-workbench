---
layout: guide
lang: tr
title: "VPN üzerinden Apple TV"
description: "Kendi sunucunuz için ücretsiz bir App Store uygulamasıyla Apple TV’de (tvOS 17 veya daha yeni) VPN kurun ya da uygulama yüklemeden Linux ev ağ geçidini kullanın."
entrance: open
order: 20.8
---

# VPN üzerinden Apple TV

[English](apple-tv.md)

Kendi uygulamamız Apple TV’de çalışmaz. İki ana seçeneğiniz vardır: Apple TV’de (tvOS 17 veya daha yeni) kendi sunucunuzu ya da açık listemizi ekleyeceğiniz ücretsiz bir üçüncü taraf VPN uygulaması yüklemek, veya Apple TV’ye hiçbir şey yüklemeden kablolu bir Linux bilgisayarda [ev ağ geçidimizi](home-gateway.tr.md) çalıştırmak.

## 1. Apple TV’de ücretsiz App Store uygulaması (tvOS 17 veya daha yeni)

### iPhone veya iPad’inizdekiyle aynı sing-box profili

1. Her iki cihaza da App Store’dan [sing-box](https://apps.apple.com/app/sing-box-mt/id6785326793) yükleyin. tvOS 17 veya üzerini, iOS ya da iPadOS 15 veya üzerini ve iki cihazda da aynı uygulama sürümünü kullanın. Kullanılabilirlik App Store bölgenize bağlıdır.
2. Telefonda veya tablette [otomatik geçişli profili ekleyin](iphone-auto-switch.tr.md). Bilgisayarda **Telefon ve diğer cihazlar → iPhone ve Apple TV** altındaki kodu tarayabilirsiniz. Profili kaydedin ve Otomatik Güncelleme seçeneğini kontrol edin.
3. Her iki cihazı da aynı ev ağına bağlayın. Aktarım için sing-box, iki cihazda da VPN’i kapatmanızı ister. Bu sırada trafik doğrudan gidebilir. Kesintisiz korumaya ihtiyacınız varsa aktarımı erteleyin. Kilidi açık telefon veya tablette sing-box’ı açık tutun.
4. Apple TV’deki sing-box uygulamasında Yeni Profil → iPhone veya iPad’den İçe Aktar → Cihaz Seç yolunu izleyin. Cihazınızı seçin, cihazdaki isteği onaylayın ve TV’de profili seçin. Cihaz görünmüyorsa sing-box için yerel ağ erişimini kontrol edin ve misafir ağında olmadığınızdan emin olun.
5. Apple TV’de içe aktarılan profili seçin, VPN’i başlatın, tvOS izin isteğini onaylayın ve istediğiniz uygulamayı açın. Telefon veya tablette VPN’i duraklattıysanız yeniden açın. TV artık telefon veya bilgisayar olmadan bağlanabilir. Bağlantıyı kesmek için TV’deki sing-box uygulamasında VPN’i kapatın.

[Resmî sing-box sayfası](https://sing-box.sagernet.org/en/docs/clients/apple/) · [tvOS içe aktarma](https://sing-box.sagernet.org/en/docs/clients/apple/features/) · [Cihaz seçme ekranı](https://github.com/SagerNet/sing-box-for-apple/blob/dev/ApplicationLibrary/Views/Profile/ImportProfileView.swift)

### Diğer ücretsiz uygulamalar

[tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes) sürümünden beri Apple TV HD ve Apple TV 4K yerleşik VPN uygulamalarını destekler. Bu ücretsiz uygulamaları da deneyebilirsiniz. Kullanılabilirlik App Store bölgenize bağlıdır.

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552), geliştirici: Supernova Nebula LLC, tvOS 17.0 veya daha yeni).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274), geliştirici: Flyfrog LLC, tvOS 17.6 veya daha yeni).

Adımlar:

1. Apple TV’de App Store’u açın ve **Karing** veya **Happ - Proxy Utility for TV** yükleyin. Taklit bir uygulama yüklememek için geliştirici adını kontrol edin.
2. [Kendi sunucunuz](i-have-a-key.tr.md) için bir bağlantı hazırlayın veya [sunucular sayfasından](https://proxyworkbench.com/servers.tr.html) bir ülke listesi bağlantısı kopyalayın.
3. Bağlantınızı Apple TV’ye eklemek için uygulamanın içe aktarma ekranını (telefon veya web adresinden) izleyin.
4. Bağlantıyı başlatın ve tvOS VPN izin isteğini onaylayın.

Açık listedeki ücretsiz sunucular, hangi sitelerin açıldığını görebilen tanımadığınız kişilere aittir: bunlar üzerinden önemli hesaplarınıza veya bankacılık uygulamalarına giriş yapmayın ([Bu güvenli mi?](is-it-safe.tr.md)).

## 2. Linux’ta ev ağ geçidi (Apple TV’de uygulama yok)

Yönlendiricinizi değiştirmeden eskiler dahil tüm Apple TV modellerinde çalışır. Yönlendiriciye Ethernet kablosuyla bağlı, her zaman açık ve Docker çalıştıran bir Linux bilgisayar gerekir. Önce [bana uyar mı](home-gateway.tr.md#bana-uyar-mı) bölümünü kontrol edin.

1. Konteyneri başlatın ve [Tüm ev için VPN](home-gateway.tr.md#kurulum) sayfasındaki `steps` komutunu çalıştırın.
2. Apple TV’de **Ayarlar → Ağ** bölümünü açın ve **Wi-Fi** veya **Ethernet** bağlantınızı seçin.
3. **IP’yi Ayarla** bölümünü açın, **Elle** seçeneğini seçin ve `steps` komutunun gösterdiği cihaz IP adresini, alt ağ maskesini ve yönlendiriciyi (konteyner adresi) girin.
4. **DNS’i Ayarla** bölümünü açın, **Elle** seçeneğini seçin ve konteyner adresini girin.
5. Trafiğin yalnızca IPv4 kullanan ağ geçidini atlamaması için yönlendirici ayarlarınızda IPv6’yı kapatın ([IPv6’yı kontrol edin](home-gateway.tr.md#ipv6yı-denetleyin)).

Apple TV’yi normal internete döndürmek için **IP’yi Ayarla** ve **DNS’i Ayarla** seçeneklerini yeniden **Otomatik** yapın.

## Diğer yollar

- **AirPlay tam ekran yansıtma:** Mac, iPhone veya iPad’de VPN’i açın ve tüm ekranı Apple TV’ye yansıtın ([Apple AirPlay](https://support.apple.com/en-us/102661)). Video oynatıcı içindeki AirPlay düğmesi VPN’i atlar çünkü videoyu Apple TV’nin kendisi indirir.
- **HDMI kablosu veya yönlendirici:** bilgisayarı HDMI ile bağlayın veya [kendi sunucunuzla bir yönlendirici](tv-console-router.tr.md#deneyimli-kullanıcılar-için-yönlendirici) kurun.

Ev tipi Apple TV modellerinde Wi-Fi ayarları altında elle proxy menüsü yoktur; tvOS’ta elle proxy için MDM yapılandırma profilleri gerekir.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
