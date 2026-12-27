---
layout: guide
lang: tr
title: "iPhone'un yerleşik VPN'i: neler yapabilir, neler yapamaz"
description: "iPhone Ayarlar bölümü neden kendi IKEv2 sunucunuzu destekler ama VLESS, WireGuard veya açık sunucu listelerini desteklemez."
entrance: open
order: 14.9
---

# iPhone'un yerleşik VPN'i: neler yapabilir, neler yapamaz

[English](iphone-built-in-vpn.md)

App Store'dan hiçbir uygulama kurmadan, yalnızca Apple'ın yerleşik **Ayarlar → VPN** bölümünü veya bir `.mobileconfig` profilini kullanarak iPhone'unuzda VPN açmak istiyorsunuz.

## VPN Gate

Sunucuları tanımadığınız kişiler işletir. Site adreslerini görebilir ve kaydedebilirler. L2TP/IPsec eski bir şifreleme yöntemi ve herkesin bildiği ortak bir anahtar kullanır.

[Uygulama ve App Store olmadan](https://proxyworkbench.com/iphone.tr.html#builtin) · Son kontrolü göster

Tarihi kontrol edin. Liste kendiliğinden güncellenmez. Profili Safari’de indirip açın ve İzin Ver’e dokunun. Ayarlar’da indirilen profili açın. Profil imzasızdır. Yüklemeden önce yalnızca VPN Gate bağlantıları içerdiğini, sertifika ve aygıt yönetimi olmadığını doğrulayın.

Genel → VPN ve Aygıt Yönetimi → VPN bölümünde bir sunucu seçip VPN’i açın. Bağlantı koparsa veriler VPN dışında gidebilir. Başka bir sunucuyu elle seçin. Tüm kayıtları silmek için Proxy Workbench · VPN Gate’i açıp Profili Sil’e dokunun.

[VPN Gate](https://www.vpngate.net/en/) üzerinden bir L2TP/IPsec sunucusu seçin ve sunucuyu işleten kişinin koşullarını okuyun. VPN listesine bir L2TP yapılandırması ekleyin. Sunucu adresini ve [giriş bilgilerini](https://www.vpngate.net/en/howto_l2tp.aspx) yazın. Tüm trafiğin VPN’den geçip geçmeyeceğini seçip kaydedin.

## IKEv2

[Apple aygıtları için kendi IKEv2 sunucunuz](iphone-own-server.tr.md)

**Telefon ve diğer cihazlar → iPhone ve Apple TV → Yerleşik VPN**

Kendi sunucunuz için yerleşik VPN’i öneririz. Kurulumdan sonra bu bilgisayara gerek kalmaz. Yalnızca kendi sunucunuzdan aldığınız bir profili kullanın. Yüklemeden önce adresi ve sertifikaları kontrol edin. XML biçiminde, en fazla 256 KB boyutunda bir IKEv2 profili seçin.

**QR kodunu göster** · Ev ağında 5 dakika içinde tek indirme. Kodu kimseyle paylaşmayın. Koddaki bağlantıyı aynı ağda Safari ile açın. Uyarı çıkarsa adresi ve sertifika parmak izini karşılaştırın. İndirmeye izin verin. 8 dakika içinde Ayarlar → Profil İndirildi → Yükle yolunu izleyin.

**İndirmeyi iptal et** · [sing-box](iphone-auto-switch.tr.md)

- **Neler yapabilir:** elle veya `.mobileconfig` profiliyle eklenen **kendi IKEv2 sunucunuza** (örneğin strongSwan) bağlanabilir; modern şifreleme (AES-256-GCM ve SHA2-256 gibi), kullanıcı adı ve parola (EAP), sertifika veya paylaşılan gizli anahtar, MOBIKE ve isteğe bağlı bağlantı kurallarını destekler. iPhone şifrelenmiş DNS için de bir `.mobileconfig` profili kabul eder (`proxy-workbench unblock share --dns`), ancak DNS tek başına VPN değildir.
- **Neler yapamaz:** Apple'ın yerleşik istemcisi `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` veya `WireGuard` desteklemez.

1. Zaten kendi IKEv2 sunucunuz varsa **Ayarlar → Genel → VPN ve Aygıt Yönetimi → VPN → VPN Konfigürasyonu Ekle** bölümünü açın, **IKEv2** seçin, Sunucu, Uzak Kimlik, Yerel Kimlik ve giriş bilgilerinizi ya da sertifikanızı girin, sonra açın.
2. IKEv2 sunucunuz size bir `.mobileconfig` dosyası veriyorsa onu **Safari** ile açın (diğer tarayıcılar dosyayı yalnızca kaydeder), **İzin Ver** seçeneğine dokunun ve 8 dakika içinde **Ayarlar → Profil İndirildi → Yükle** yolunu izleyin ([Apple](https://support.apple.com/102400)).
3. Açık sunucu listemizi veya bir VLESS, Trojan, Shadowsocks ya da WireGuard anahtarını bilgisayarsız kullanmak için App Store'dan ücretsiz bir uygulama kurun: [iPhone'unuz: size uyan tek yol](iphone.tr.md) ve [iPhone için beş ücretsiz uygulama](iphone-apps.tr.md).
4. Uygulama kuramıyorsanız ve aynı Wi-Fi ağında bir bilgisayarınız varsa tek satırlık Wi-Fi proxy veya şifrelenmiş DNS profilini kullanın: [Şifrelenmiş DNS ve Wi-Fi proxy](iphone-dns-proxy.tr.md).

## İşe yaramadıysa

- **Yerleşik IKEv2 Bağlanıyor yazısında kalıyor veya kopuyor.** Ağınız IKEv2'yi (UDP 500/4500) engelliyor olabilir ya da sunucu yeni iOS sürümlerinin bıraktığı eski şifrelemeleri kullanıyordur. [Hiddify veya Karing](iphone.tr.md) içinde gizlenmiş bir protokole geçin.
- **İndirilen `.mobileconfig` kayboldu.** 8 dakika içinde **Ayarlar → Profil İndirildi** bölümünden yükleyin. Eski profilleri **Ayarlar → Genel → VPN ve Aygıt Yönetimi** bölümünden kaldırın.
- **iPhone'unuz için hangi seçeneğin uygun olduğundan emin değilsiniz.** [iPhone'unuz: size uyan tek yol](iphone.tr.md) sayfasındaki üç kısa soruyu yanıtlayın.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
