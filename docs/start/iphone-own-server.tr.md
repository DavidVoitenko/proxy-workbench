---
layout: guide
lang: tr
title: "Apple aygıtları için kendi IKEv2 sunucunuz"
description: "Kendi Linux sunucunuzda strongSwan IKEv2 kurun ve ek uygulama olmadan hazır bir .mobileconfig VPN profili yükleyin."
entrance: open
order: 14.95
---

# Apple aygıtları için kendi IKEv2 sunucunuz

[English](iphone-own-server.md)

App Store’dan hiçbir uygulama yüklemeden, yalnızca Apple’ın yerleşik **Ayarlar → VPN** bölümünü kullanarak iPhone, iPad, Mac veya Apple TV’nizde VPN kullanmak istiyorsunuz. Tek bir komut, kendi Debian veya Ubuntu sunucunuza sistem paketlerinden strongSwan IKEv2 kurar ve bir `.mobileconfig` profili oluşturur.

- **Gerekenler:** bir Linux sunucu (systemd kullanan Debian veya Ubuntu), SSH anahtarıyla erişim ve barındırma panelinde açık UDP 500 ile 4500 bağlantı noktaları. Let’s Encrypt sertifikası istiyorsanız sunucuya bir alan adı yönlendirin ve TCP 80 bağlantı noktasını açın.
- **İki sertifika seçeneği:** `--cert ca` bilgisayarınızda kendi sertifika yetkilinizi oluşturur (özel anahtarı bilgisayarınızdan hiç çıkmaz) ve düz IP adresiyle ya da alan adıyla çalışır. `--cert letsencrypt --domain vpn.example.org` herkese açık bir Let’s Encrypt sertifikası alır ve otomatik yenilemeyi ayarlar.
- **Açık sınır:** IKEv2 trafiği gizlemez. VPN protokollerini (UDP 500/4500) engelleyen ağlarda bağlanıyor yazısında kalabilir veya kopabilir. Bu durumda gizlenmiş bir sunucu kullanın: [iPhone’unuz: size uyan tek yol](iphone.tr.md) ve [iPhone’un yerleşik VPN’i](iphone-built-in-vpn.tr.md).

## 1. Sunucuyu önizleyin ve kurun

Önce sunucunun ana bilgisayar anahtarını inceleyin ve parmak izini barındırma panelinizle karşılaştırın:

```sh
proxy-workbench unblock server host-key YOUR_SERVER_IP
```

Sunucuya dokunmadan tüm değişiklikleri önizleyin:

```sh
proxy-workbench unblock ikev2 preview \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone
```

strongSwan’ı kurun ve ilk `.mobileconfig` profilinizi kaydedin (bir şeyi değiştirmeden önce onay ister):

```sh
proxy-workbench unblock ikev2 install \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone \
  --output iphone.mobileconfig
```

Let’s Encrypt için `--cert letsencrypt --domain vpn.example.org` ekleyin.

Her profil tüm trafiği VPN üzerinden gönderir (`IncludeAllNetworks`, evdeki yerel cihazlar erişilebilir kalır) ve gerektiğinde kendiliğinden açılır. Ev Wi-Fi ağınızı atlamak için `--except-wifi "Home"`, yalnızca elle bağlanmak için `--no-always` ekleyin.

## 2. Profili Apple cihazlarına yükleyin

Profili yerel Wi-Fi üzerinden QR kodu olarak göndermek için şunu çalıştırın:

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

- **iPhone ve iPad:** bağlantıyı **Safari** ile açın (diğer tarayıcılar dosyayı yalnızca kaydeder), **İzin Ver** düğmesine dokunun, ardından 8 dakika içinde **Ayarlar → Profil İndirildi → Yükle** yolunu izleyin. VPN’i **Ayarlar → VPN** bölümünden açın.
- **Mac:** `.mobileconfig` dosyasını açın, ardından **Sistem Ayarları → Genel → Aygıt Yönetimi** (System Settings → General → Device Management) bölümüne gidip yükleyin. VPN’i **Sistem Ayarları → Ağ → VPN** bölümünden açın.
- **Apple TV:** tvOS’ta profil indirmek için doğrudan tarayıcı yoktur. `.mobileconfig` dosyasını Apple Configurator ile veya bir MDM profil adresi üzerinden yükleyin, ardından **Ayarlar → Genel → Ağ → VPN** bölümünden VPN’i açın.

## 3. Cihaz ekleyin veya erişimi iptal edin

Her cihaz kendi kullanıcı adı ve parolasını alır; böylece bir telefonu kaybetmeniz diğerlerini etkilemez:

```sh
proxy-workbench unblock ikev2 add iPad --platform ipad --output ipad.mobileconfig
proxy-workbench unblock ikev2 devices
proxy-workbench unblock ikev2 revoke iPad
```

Erişim iptali sunucuyu günceller ve yalnızca o cihazın etkin oturumunu hemen keser.

## 4. Kontrol edin veya tamamen kaldırın

strongSwan’ın çalıştığını ve UDP 500 ile 4500 bağlantı noktalarını dinlediğini kontrol edin:

```sh
proxy-workbench unblock ikev2 status
```

Yapılandırmayı, güvenlik duvarı ve NAT kurallarını kaldırın, yönlendirmeyi eski hâline getirin ve yalnızca bu komutun eklediği paketleri silin:

```sh
proxy-workbench unblock ikev2 remove
```

Her Apple cihazında **Ayarlar → Genel → VPN ve Aygıt Yönetimi** bölümünü açın ve **Profili Sil** düğmesine dokunun.

## İşe yaramadıysa

- **VPN bağlanıyor yazısında kalıyor.** Barındırma panelinizde UDP 500 ve 4500 bağlantı noktalarının açık olduğunu kontrol edin. Ağ IKEv2’yi engelliyorsa [iPhone’unuz: size uyan tek yol](iphone.tr.md) rehberindeki gizlenmiş bir protokole geçin.
- **Let’s Encrypt başarısız oluyor.** Alan adınızın sunucu IP adresine yönlendirildiğinden ve TCP 80 bağlantı noktasının boş ve açık olduğundan emin olun. Değilse `--cert ca` kullanın.
- **İndirilen profil kayboldu.** Dosyayı **Safari**’de açıp 8 dakika içinde **Ayarlar → Profil İndirildi** bölümüne gidin.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
