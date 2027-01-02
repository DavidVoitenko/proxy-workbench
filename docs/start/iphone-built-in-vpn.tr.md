---
layout: guide
lang: tr
title: "iPhone'un yerleşik VPN'i: neler yapabilir, neler yapamaz"
description: "Safari’de bir VPN Gate profili yükleyin, sunucuları elle değiştirin veya profili kaldırın. Kendi IKEv2 sunucunuzu ne zaman kullanacağınızı öğrenin."
entrance: open
order: 14.9
---

# iPhone'un yerleşik VPN'i: neler yapabilir, neler yapamaz

[English](iphone-built-in-vpn.md)

Uygulama kurabiliyorsanız önce [otomatik profili](iphone-auto-switch.tr.md) deneyin; bir sunucu çalışmayı bıraktığında kendiliğinden başka bir sunucuya geçer. [Kendi IKEv2 sunucunuzu](iphone-own-server.tr.md) da kullanabilirsiniz. Aşağıdaki VPN Gate seçeneği ne uygulama ne de geliştirici hesabı gerektirir.

## Kendi IKEv2 profilinizi QR koduyla aktarın

1. iPhone ve bilgisayarı aynı ev ağına bağlayın. Proxy Workbench’te **Telefon ve diğer cihazlar → iPhone ve Apple TV → Yerleşik VPN** yolunu açın.
2. Uygulamada zaten bir IKEv2 sunucusu kuruluysa cihazınızı seçin. Değilse en fazla 256 KB boyutunda mevcut XML `.mobileconfig` dosyanızı seçin. Profiller parola ve sertifika içerebilir; yalnızca kendi sunucunuzdan aldığınız bir dosyayı kullanın.
3. **QR kodunu göster** düğmesine basın ve kodu kimseyle paylaşmayın. Beş dakika içinde kamerayla Safari’de açın. Tarayıcı sertifika uyarısı verirse adresi ve SHA-256 parmak izini bilgisayar ekranıyla karşılaştırın. Farklıysa veya kontrol edemiyorsanız iptal edin. Bağlantı ilk indirmeden sonra kapanır.
4. İndirmeye izin verin, **Ayarlar → Profil İndirildi** bölümünü açıp sunucu adresini, sertifikaları ve isteğe bağlı bağlantı kurallarını kontrol edin. Profili sekiz dakika içinde yükleyin ve VPN’i açın. Artık bilgisayar kapalı olabilir.

Bağlantıyı geri çekmek için **İndirmeyi iptal et** düğmesine basın. Yüklü bir profili kaldırmak için **Ayarlar → Genel → VPN ve Aygıt Yönetimi** bölümünü açın, profili seçin ve **Profili Sil** düğmesine dokunun.

## VPN Gate’e bağlanmadan önce

[VPN Gate](https://www.vpngate.net/en/) sunucularını işleten gönüllüler tanımadığınız kişilerdir. Ziyaret ettiğiniz site adreslerini ve şifrelenmemiş trafiği görebilirler. VPN Gate [bağlantı kayıtlarını en az üç ay saklar](https://www.vpngate.net/en/about_abuse.aspx). L2TP/IPsec eski bir şifreleme yöntemi ve herkesin bildiği ortak bir anahtar kullanır. Bu bağlantı üzerinden parola veya bankacılık bilgisi göndermekten kaçının.

Bu VPN’i açtığınızda profil, telefondan tüm trafiği seçili sunucu üzerinden göndermesini ister. Bağlantı koparsa trafik VPN dışından gidebilir. Telefon sunucuları değiştirmez ve bu listeyi kendiliğinden yenilemez.

## Yükleyin ve bir sunucu seçin

1. **Safari**’de [Uygulama ve App Store olmadan](https://proxyworkbench.com/iphone.tr.html#builtin) bölümünü açın. Bölümü genişletip “Son kontrolü göster” seçeneğine dokunun. Tarihi ve ülkeleri kontrol edin. Profil kullanılamıyorsa aşağıdaki elle kurulum bölümüne bakın.
2. “VPN profilini indir” seçeneğine dokunun. Safari `iphone-builtin.mobileconfig` dosyasını kaydederse İndirilenler’de açın. **İzin Ver** düğmesine dokunun. [8 dakika](https://support.apple.com/102400) içinde **Ayarlar → Profil İndirildi** bölümünü açın.
3. Profil imzasızdır. “Proxy Workbench · VPN Gate” profilinin yalnızca VPN bağlantıları içerdiğini, sertifika veya aygıt yönetimi eklemediğini kontrol edin. **Yükle** düğmesine dokunun ve iPhone parolanızla onaylayın.
4. **Ayarlar → Genel → VPN ve Aygıt Yönetimi → VPN** bölümünü açın. **VPN Gate 01** seçeneğini belirleyip VPN’i açın. Elle değiştirmek için VPN’i kapatın, başka bir kayıt seçin ve yeniden bağlanın. Harfler, kontrol sırasında görülen çıkış ülkesini gösterir.

Bağlantıyı kesmek için VPN’i kapatın. Bu profilden gelen tüm kayıtları kaldırmak için **Ayarlar → Genel → VPN ve Aygıt Yönetimi** bölümüne gidin, “Proxy Workbench · VPN Gate” seçeneğini açın ve **Profili Sil** düğmesine dokunun.

## İşe yaramadıysa

- **Profil yok veya tarih eski.** Denetleyici, [VPN Gate listesini](https://www.vpngate.net/api/iphone/) kullanır ve yalnızca akademik kullanım için işaretlenmiş sunucuları atlar. Çıkış adresini, ülkeyi, web sitesi yanıtını ve hızı arada bir dakika bırakarak iki kez kontrol eder. Üçten az sunucu geçerse önceki profil kullanılabilir kalır. Bir sunucu daha sonra çevrimdışı olabilir. Telefonunuzdaki listeyi güncellemek için yeni profili indirip yükleyin.
- **Tek bir bağlantıyı elle kurun.** [VPN Gate](https://www.vpngate.net/en/) sayfasında L2TP/IPsec olarak işaretlenmiş herkese açık bir sunucu bulun ve işletmecinin koşullarını kontrol edin. VPN listesinde “VPN Konfigürasyonu Ekle” seçeneğine dokunun, **L2TP** seçin ve sunucu adresini girin. [Herkese açık hesap, parola ve ortak gizli anahtar](https://www.vpngate.net/en/howto_l2tp.aspx) değerlerinin üçü de `vpn`’dir. Tüm trafiğin gönderilip gönderilmeyeceğini seçip kaydedin.
- **Bağlantı yok.** Bazı ağlar L2TP/IPsec veya IKEv2 protokollerini engeller. Başka bir sunucu, [Wi-Fi proxy’si](iphone-dns-proxy.tr.md) veya bir [iPhone uygulaması](iphone.tr.md) deneyin. VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC ve WireGuard için uygulama gerekir. Şifreli DNS tek başına VPN sağlamaz.

## iOS neleri destekler

[Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web), L2TP, IPsec ve IKEv2 protokollerini listeler. iOS 17 ile 27 arasında [Apple profil şeması](https://github.com/apple/device-management/blob/release/mdm/profiles/com.apple.vpn.managed.yaml), elle yüklenen tek bir profilde birden fazla VPN kaydına (`com.apple.vpn.managed`) izin verir. Linux üzerinde yapılan bir kontrol, iPhone’unuzun mutlaka bağlanacağını garanti edemez.

IPsec üzerinden L2TP için [Apple](https://support.apple.com/guide/deployment/depae3d361d0/web) bir MS-CHAPv2 parolası ve ortak gizli anahtar belgeler. Telefon şifrelemeyi sunucuyla kararlaştırır; L2TP profili şifreleme yöntemini doğrudan seçemez. Denetleyici SHA-1 ile AES-128 veya AES-256 kullanır. Apple, bu L2TP kurulumunda **İstek Üzerine Bağlan** özelliğini açıkça doğrulamaz; elle bağlanın.

Otomatik bağlantılar için güvenilir bir sunucudan uyumlu bir IKEv2 profili kullanın. Elle kurulum için “VPN Konfigürasyonu Ekle” bölümünde **IKEv2** seçin ve sunucu adresini, uzak kimliği ve hesabı girin. Güncel sistemlerde AES ve SHA-2 kullanın. Apple, iOS 26 ile birlikte IKEv2 profil ayarlarından DES, 3DES ve SHA-1 seçeneklerini kaldırdı.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
