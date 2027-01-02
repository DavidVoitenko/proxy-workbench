---
layout: guide
lang: tr
title: "VPN sonrası interneti düzelt"
description: "Windows, macOS veya Linux’ta kapatılan ya da kaldırılan bir VPN’in bıraktıklarını bulun, onayınızla ayarları geri yükleyin ve Windows VPN hata kodlarına bakın."
entrance: both
order: 6.5
---

# VPN sonrası interneti düzelt

[English](fix-internet.md)

Bir VPN’i kapattınız veya kaldırdınız ve siteler artık açılmıyor. Başka bir program geride bir proxy veya DNS adresi bırakmış olabilir. Önce bir VPN uygulamasını kapatmak veya silmek için [Herhangi bir VPN nasıl kapatılır veya kaldırılır](turn-off-vpn.tr.md) rehberine bakın.

**Gereken kart: VPN sonrası interneti düzelt**

## 1. Değişiklik yapmadan inceleyin

**VPN sonrası interneti düzelt** kartını açın ve **İncele** düğmesine basın. Denetim bilgisayarınızda kalır, hiçbir şeyi değiştirmez ve hiçbir siteyi açmaz.

Şunlara bakar:
- Windows, macOS ve Linux’ta sistem proxy’si ve otomatik proxy seçimi (PAC veya WPAD).
- Çalışan bir DNS hizmeti yokken `127.0.0.1` adresini veya kullanılamayan bir adresi gösterenler dahil DNS adresleri.
- VPN uygulamalarının bıraktığı varsayılan yollar ve ağ bağdaştırıcıları.
- Bilinen VPN ve proxy araçlarının arka plan hizmetleri.
- Proxy ortam değişkenleri (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `FTP_PROXY`, `NO_PROXY`).
- Windows hizmet proxy’si (WinHTTP) ve Windows DNS kuralları (NRPT).
- Proxy’yi yeniden açabilecek başlangıç uygulamaları ve zamanlanmış görevler.

Bir satırın yanında görünen uygulama adları ipucudur. Gerçek neden farklı olabilir.

## 2. Onayınızla düzeltin ve Geri al

İncelemeden sonra uygulama yapabileceği güvenli değişikliklerin bir listesini gösterir. Sizin yerinize hiçbir şey işaretlenmez.

1. Listeyi okuyun ve yalnızca istediğiniz adımları işaretleyin.
2. **Seçilenleri uygula** düğmesine basın. Uygulama her adımdan önce önceki değeri `~/.proxy-workbench/repair/undo.json` dosyasına kaydeder.
3. Ayarları geri almak için **İncele** düğmesine basın, kayıtlı adımları işaretleyin ve **Geri al** düğmesine basın.

Denetimi yeniden çalıştırmak kayıtlı yedekleri bozmaz. Yedeklemeden sonra dışarıdan bir araç bir ayarı değiştirdiyse uygulama hem ayara hem yedeğe dokunmaz.

**İş bilgisayarı veya yönetilen bilgisayar.** Grup ilkeleri, MDM profilleri veya NRPT kuralları varsa kart yalnızca inceleme moduna geçer. Yöneticinize danışın.

**Proxy Workbench’in kendisi.** Uygulamanın kendi bağlantısı, koruması veya kurtarma işlemi etkinse kart kendi geri yükleme akışıyla çakışmamak için yalnızca inceleme yapar. Proxy Workbench’in ayarladığı her şeyi kaldırmak için [Uygulamayı kaldırın](remove-the-app.tr.md) rehberine bakın.

## 3. Proxy kendi kendine yeniden açılıyor

Bazı programlar oturum açıldığında veya belirli aralıklarla sistem proxy’sini yeniden açar. İnceleme şunları işaretler:
- **Windows:** Adlarında veya komutlarında bir VPN ya da proxy ayarı yazan bir ifade (`ProxyEnable`, `ProxyServer`, `AutoConfigURL`, `winhttp set proxy`, `Set-ItemProperty` veya `reg add`) geçen başlangıç öğeleri ve etkin zamanlanmış görevler.
- **macOS:** `~/Library/LaunchAgents` içindeki etkin plist dosyaları.
- **Linux:** `~/.config/autostart` içindeki etkin `.desktop` dosyaları.

Proxy ayarı yazdığı belirtilen satırlar, komutun proxy ayarlarını değiştirdiğini gösterir. Başlangıç, Görev Zamanlayıcısı, Oturum Açma Öğeleri veya masaüstü otomatik başlatma ayarlarını açın, o adı bulun ve programın içinde otomatik proxy kurulumunu kapatın.

## 4. WSL 2 ve Docker

İki ayar ayrı olarak sunulur ve yalnızca işaretlerseniz uygulanır.

- **WSL 2 (Windows 11 derleme 22621 veya daha yeni):** Yorumlara, satır sonlarına ve diğer bölümlere dokunmadan `~/.wslconfig` dosyasındaki `[wsl2]` altına `dnsTunneling=true` ve `autoProxy=true` ekler. Uyguladıktan veya geri aldıktan sonra çalışmanızı kaydedip WSL’i yeniden başlatın.
- **Docker:** `docker run --env-file` için `http://host.docker.internal:<port>` adresini gösteren `~/.proxy-workbench/repair/docker-proxy.list` dosyasını oluşturur. Uygulama Docker kimlik bilgilerini asla açmaz. Linux Engine’de `--add-host=host.docker.internal:host-gateway` ekleyin. `DOCKER_HOST`, `DOCKER_CONTEXT` veya `DOCKER_CONFIG` ayarladıysanız bu ayarları doğrudan Docker’da inceleyin.

## 5. Windows VPN hata kodları

Onarım kartındaki **Windows VPN hata kodu** alanına bir kod girin veya çevrimdışı olarak şu komutu çalıştırın:

```sh
proxy-workbench diagnose vpn-error 809
```

Desteklenen kodlar:

- **628:** Sunucu bağlantıyı sonlandırdı. **Ayarlar → Ağ ve internet → VPN** bölümünü açın. Bağlantıyı seçin, adresi ve VPN türünü sağlayıcınızla kontrol edip yeniden deneyin.
- **691:** Oturum açma reddedildi. VPN bölümünde bağlantıyı seçin → **Gelişmiş seçenekler** → **Oturum açma bilgilerini temizle** yolunu izleyin. Bilgilerinizi yeniden girin. Sorun sürerse yöneticinizden erişimi kontrol etmesini isteyin.
- **720:** Ağ protokolü anlaşması başarısız oldu. Win+R tuşlarına basın, `ncpa.cpl` yazın ve VPN özellikleri → **Ağ** sekmesini açın. Sağlayıcınızın istediği IPv4 veya IPv6 protokolünün etkin olduğunu kontrol edin.
- **789:** L2TP/IPsec güvenlik anlaşması başarısız oldu. VPN özellikleri → **Güvenlik** → **Gelişmiş ayarlar** bölümünü açın. Kimlik doğrulama yöntemini, sertifikayı veya ortak anahtarı yöneticinizle doğrulayın.
- **806:** Sunucu yanıt verdi ama tünel kurulamadı. PPTP için yöneticiden GRE’yi (protokol 47) kontrol etmesini isteyin. Sağlayıcınız destekliyorsa VPN ayarlarında başka bir tür seçin.
- **809:** VPN sunucusu zamanında yanıt vermedi. VPN → **Gelişmiş seçenekler** → **Düzenle** bölümünü açın ve adresi kontrol edin. IPsec için yöneticiden UDP 500 ve 4500 bağlantı noktalarını kontrol etmesini isteyin.
- **868:** DNS sunucu adını çözümleyemedi. VPN → **Gelişmiş seçenekler** → **Düzenle** bölümünü açın ve adı kontrol edin. Ad doğruysa onarım kartında **İncele** düğmesine basıp DNS’i kontrol edin.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
