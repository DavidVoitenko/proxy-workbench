---
layout: guide
lang: tr
title: "Ev bilgisayarına uzaktan erişim"
description: "Ev bilgisayarına uzaktan erişim: Moonlight, Steam Link, TCP. Bilgisayarı açık tutun. CGNAT için aracı gerekebilir."
entrance: open
order: 34.4
---

# Ev bilgisayarına uzaktan erişim

[English](home-pc-remote.md)

| Ön ayar | İzin verilen bağlantı noktaları | Kapalı kalanlar |
| --- | --- | --- |
| `desktop` | TCP `3389` (veya özel bir bağlantı noktası, ör. VNC için `5900`) | Diğer tüm bağlantı noktaları, ev ağı, internet |
| `files` | TCP `22` (veya özel bir bağlantı noktası, ör. SMB için `445`) | Diğer tüm bağlantı noktaları, ev ağı, internet |
| `single` | Seçtiğiniz tek bağlantı noktası (`tcp`, `udp` veya ikisi) | Diğer tüm bağlantı noktaları, ev ağı, internet |
| `moonlight` | TCP `47984, 47989, 48010`; UDP `47998, 47999, 48000` | Diğer tüm bağlantı noktaları, ev ağı, internet |
| `steam_link` | TCP `27036`; UDP `27031, 27036` | Diğer tüm bağlantı noktaları, ev ağı, internet |

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## Pencereden yönetin

**İnternet → Tüm yöntemler ve ayarlar → Başka şehirden ev bilgisayarı** bölümünü açın (veya **Araçlar** sayfasında **Ev bilgisayarı** araması yapın).

1. **Varsayılan olarak kapalıdır.** Önizlemeyi inceleyip erişimi açana kadar uygulama hiçbir depolama dosyası oluşturmaz ve hiçbir bağlantı noktası açmaz.
2. **Açılacakları seçin:** masaüstü (`RDP · TCP 3389` veya `VNC · TCP 5900`), dosyalar (`SFTP / SSH · TCP 22` veya `SMB · TCP 445`), **Moonlight**, **Steam Link** veya tek bir özel bağlantı noktası (`TCP`, `UDP` veya ikisi).
3. **Zorunlu bitiş süresi belirleyin.** 1 saat ile 30 gün (720 saat) arasında bir süre girmeden erişim açılamaz. Süre dolunca uygulama cihazın erişimini iptal eder; WireGuard’dan kendiniz çıkarırsınız (adım 7).
4. **Önizlemeyi inceleyin.** **Neyin değişeceğini gör** seçeneğini seçin; bağlantı noktalarını, süreyi, NAT notunu ve başkalarının ne görebildiğini kontrol edin (sağlayıcınız ev adresini ve geçerli VPN dışındaki doğrudan bağlantıyı görür; WireGuard içindeki trafik ise şifrelidir). Ardından **Erişimi aç ve kod al** seçeneğini seçin.
5. **İkinci cihazınızı bağlayın.** Tek kullanımlık kodu özel olarak gönderin ya da **WireGuard profilini hazırla** seçeneğini seçip `.conf` dosyasını (veya QR kodunu) ikinci cihazınızdaki WireGuard’a içe aktarın. Terminalden alınmış mevcut bir tek kullanımlık kodu **Mevcut tek kullanımlık kodu etkinleştir** altında da kullanabilirsiniz.
6. **Diğer bağlantı noktalarını kapatın ve evde tüneli başlatın.** **Bu bilgisayarın profili** seçeneğini seçin. Önce bu bilgisayarın güvenlik duvarında `10.66.0.0/24` adresleri için yalnızca seçili bağlantı noktalarına izin verin, ardından profili WireGuard’da uygulayın. WireGuard tek başına bağlantı noktalarını sınırlamaz. Bu kural olmadan ikinci cihaz, bu bilgisayarın ağa açtığı her şeyi görebilir.
7. **Kapatın.** **Bağlantıyı kes** tek bir cihazın erişimini, **Erişimi kapat** ise tüm cihazların erişimini iptal eder. Çalışan bir WireGuard tüneli bundan haberdar olmaz; tüneli kapatın veya bu bilgisayar için yeni profili uygulayın. Süre dolduğunda da aynı şeyi yapın. Liste hangi cihazların etkinleştirme beklediğini ve hangilerinin erişiminin geçerli olduğunu gösterir. WireGuard üzerinden yapılan bağlantıların kendisi burada gösterilmez; onları WireGuard uygulamasında görürsünüz.

Etkin koruma modları (bağlantı koparsa kesme, Her zaman gizle, çift koruma veya Tor), uygulamanın yeni erişimi reddetmesine ve kendi oturumunu durdurmasına neden olur. WireGuard’da başlattığınız bir tüneli oradan kapatın. Sağlayıcı NAT arkasında doğrudan gelen bağlantılar başarısız olabilir; bu durumda erişilebilir kendi aktarıcınızı (`HOST:PORT`) kullanın.

## Terminalden

### 1. WireGuard · UDP 51820

Ev bilgisayarını uyanık tutun. `HOST` yerine erişilebilir bir WireGuard adresi yazın. CGNAT arkasındaysanız mevcut bir aktarıcı gerekebilir (`--endpoint` yerine `--relay HOST:PORT`). Önizleme, bağlantı noktası açmadan veya erişilebilirliği denemeden girdilerinizi kontrol eder. Adres verilmezse varsayılan değer yalnızca bu bilgisayar için yereldir.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
```

### 2. CODE → WireGuard

Aynı ev bilgisayarında ve aynı veri klasörüyle iki dakika içinde `CODE` yerine önizlemeden aldığınız onay kodunu yazın. İki komutu sırayla çalıştırın. İkinci komut girdi beklediğinde tek kullanımlık bileti yapıştırın. Varsayılan olarak 15 dakika sonra süresi dolar.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Diğer cihaza yalnızca oluşan istemci profilini özel olarak gönderin ve WireGuard’a içe aktarın. Sonraki komuttan çıkan ana bilgisayar profilini ev bilgisayarında saklayın. Orada uygulayın ve bağlanmadan önce güvenlik duvarınızla erişimi sınırlayın. Komutlar dosyaları hazırlar. WireGuard, yönlendirme ve bağlantı noktası kısıtlamaları ayrıca ayarlanmalıdır. Bu doğrudan bağlantı geçerli VPN dışında çalışır. Korumanızla çakışıyorsa kapalı tutun.

```sh
proxy-workbench peers wg-host
```

### 3. PEER_ID

Tüneli kapatın, kimliği bulun ve `PEER_ID` yerine yazın. Erişim iptal edildikten veya süresi dolduktan sonra güncellenmiş ana bilgisayar profilini uygulayın ya da eşi WireGuard’da kaldırın. Daha önce içe aktarılmış bir kopya güncellenene kadar etkin kalır.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Seyahatte ev internetini kullanın](home-exit.tr.md) · [Arkadaşınızla Minecraft oynayın](minecraft-with-friend.tr.md)

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
