---
layout: guide
lang: tr
title: "Tek dosyada şifreli DNS ve tek satırlık Wi-Fi proxy’si"
description: "Proxy Workbench’in uygulamasız iPhone için zaten sundukları: şifreli DNS profili ve tek satırlık otomatik Wi-Fi proxy’si."
entrance: open
order: 14.6
---

# Tek dosyada şifreli DNS ve tek satırlık Wi-Fi proxy’si

[English](iphone-dns-proxy.md)

Her iki seçenek de Proxy Workbench’te zaten var ve aynı Wi-Fi’deki bir bilgisayar üzerinden çalışır: şifreli DNS profili terminalden sunulur, tek satırlık Wi-Fi proxy’si ise doğrudan masaüstü uygulamasının içindedir. İkisi de ev Wi-Fi ağı dışında tam bir VPN’in yerini tutmaz.

## Tek dosyada şifreli DNS (iOS 14 ve üzeri)

Bir `.mobileconfig` profili, DNS sorgularını Cloudflare (`cloudflare`), Google (`google`), Quad9 (`quad9`) veya AdGuard (`adguard`) üzerinden şifreler. Bu bir VPN değildir: yalnızca DNS sorgularını basit engellerden gizler ve IP adresinizi değiştirmez ([Proxy, VPN, Tor veya DNS](vpn-proxy-tor-dns.tr.md)).

1. Bilgisayardaki bir terminalde şunu çalıştırın:

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   `cloudflare` yerine `google`, `quad9` veya `adguard` yazabilirsiniz.
2. Aynı Wi-Fi’deki iPhone kamerasıyla QR kodunu tarayın ve sayfayı **Safari**’de açın (diğer tarayıcılar profili yüklemez). Bilgisayarınızın sertifikasıyla ilgili uyarı beklenen bir durumdur: yalnızca adres eşleşiyorsa devam edin.
3. **Ayarı indir** ve **İzin Ver** seçeneklerine dokunun.
4. 8 dakika içinde **Ayarlar → Profil İndirildi** bölümünü açın ve **Yükle**’ye dokunun ([Apple](https://support.apple.com/102400)).

Profili daha sonra kaldırmak için **Ayarlar → Genel → VPN ve Aygıt Yönetimi** bölümünü açın ve **Profili Sil**’e dokunun ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)). Masaüstü uygulamasında veya web sitesinde doğrudan `.mobileconfig` indirme düğmesi henüz yok: şimdilik yalnızca terminalden çalışır. Daha fazla ayrıntı: [Bilgisayardan telefon bağlama](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone).

## Wi-Fi’de tek satırlık proxy

Bu yöntem, iPhone’a hiçbir uygulama yüklemeden Safari’yi ve çoğu iPhone uygulamasını bilgisayarınızdaki Proxy Workbench bağlantısından geçirir ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)).

1. Bilgisayarda **İnternet** bölümünü açın, **Bağlan** düğmesine basın ve **Bağlandınız** yazısını bekleyin.
2. **Tüm yöntemler ve ayarlar → Telefon, TV, oyun konsolu veya yönlendirici bağlayın → iPhone → Uygulamasız, bu Wi‑Fi üzerinden** yolunu izleyin. (Terminal: `proxy-workbench unblock share --wifi`.)
3. iPhone’da QR kodunu tarayın ve **Adresi kopyala** düğmesine dokunun.
4. **Ayarlar → Wi-Fi** bölümünü açın, ağınızın yanındaki “i” simgesine dokunun, en altta **Proxy’yi Yapılandır** seçeneğini açın, **Otomatik**’i seçin, adresi **URL** alanına yapıştırın ve **Kaydet**’e dokunun.
5. Telefon sayfasına dönün ve **Denetle** düğmesine dokunun.

**Sınırlar:** yalnızca bilgisayar aynı Wi-Fi’de açık kaldığı sürece çalışır (yakınınızda bilgisayar olmadan uzaktan tek satırlık proxy kullanılamaz). Aramalar, oyunlar, e-posta ve bazı mesajlaşma uygulamaları bilgisayardan geçmez. İşiniz bitince **Proxy’yi Yapılandır** ayarını **Kapalı** yapın; yoksa bilgisayar kapalıyken siteler takılır. Daha fazla ayrıntı: [iPhone'u bağlayın: üç yol](phone-iphone.tr.md#2-uygulamasız-bu-wi-fide).

Bilgisayarınız ücretsiz sunucular kullanıyorsa bunları yabancılar işletir ve hangi siteleri açtığınızı görür. Bu sunucular üzerinden parola girmeyin veya bankanızı açmayın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
