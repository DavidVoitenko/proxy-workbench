---
layout: guide
lang: tr
title: "Kendi VPN sunucunuz için yönlendirici dosyası hazırlayın"
description: "Altı yönlendirici ailesi için WireGuard profili veya OpenClash için VLESS profili oluşturun. Dosyayı çevrimdışı denetleyin ve geri dönüş yolunu saklayın."
entrance: open
order: 34.1
---

# Kendi VPN sunucunuz için yönlendirici dosyası hazırlayın

[English](home-router.md)

[Kendi sunucunuza](own-server.tr.md) ve yönlendirici için ayrı bir istemci profiline ihtiyacınız var. Aynı WireGuard istemcisini bir telefonda aynı anda kullanmayın. Ücretsiz açık listeleri yönlendiricide kullanmayın. Komut tek bir yerel dosya alır ve sunucunun kime ait olduğunu doğrulayamaz.

## Dosyayı hazırlayın

1. **Önce bilgisayarınıza bir yedek kaydedin.** Mevcut DNS, rotalar, cihaz kuralları ve VPN ayarlarını not edin. Test ederken yönlendiriciye kabloyla bağlı kalın. Yeni bir profil adı kullanın.
2. Proxy Workbench kurulu Linux veya macOS'ta kişisel profilinizi özel bir yerel klasöre `input.conf` olarak kaydedin. Sınır 16 KiB'dir. Normal bir dosya kullanın ve anahtarı komut satırının dışında tutun.
3. Aşağıdaki ilk sütundan bir ad seçin. Örneğin Keenetic için şunu çalıştırın:

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. İçe aktarmadan önce `router-kit/steps.txt` dosyasını açın. Program profili çevrimdışı denetler, içe aktarma dosyasını `0600` izinleriyle yazar ve yönlendiriciye dokunmaz. Her seferinde yeni bir klasör seçin. Klasörü ve yedeği gizli tutun.

WireGuard için tek arayüz, tek eş (peer), tek IPv4 adresi ve `AllowedIPs = 0.0.0.0/0` içeren standart bir istemci dosyası gerekir. IPv6 adresi eklerseniz onunla birlikte `::/0` değerini de ekleyin. Yalnızca IPv4 içeren bir profil, IPv6 trafiğinin tüneli atlamasını önlemek için `::/0` içerebilir. Betikler, arama alanları, AmneziaWG ve çakışan rotalar reddedilir. Program temiz bir `home.conf` yazar ve yeniden ayrıştırır. İçe aktarmadan önce modelinizin IPv6, DNS ve ek alan desteğini denetleyin.

VLESS, [OpenClash](https://github.com/vernesong/OpenClash) ve uyumlu bir Mihomo çekirdeğine sahip `openwrt` içindir. Giriş dosyasına TLS sertifika denetimi veya Reality içeren tek bir VLESS bağlantısı kaydedin. Komut `home.yaml` üretir. OpenClash'te **Config Manage → Upload** yolunu kullanın. Etkinleştirmeden önce yönlendirme ve DNS ayarlarını denetleyin. Bu, OpenWrt için ayrı bir pakettir. Tablodaki diğer hedeflerin hiçbiri bu komutta VLESS kabul etmez.

## WireGuard nereye içe aktarılır

Modeliniz için üreticinin rehberini kullanın. Adı geçen istemci veya içe aktarma seçeneği yoksa burada durun.

| Ad | İçe aktarma ve yönlendirme |
| --- | --- |
| `openwrt` | [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js) ile [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client). Network → Interfaces bölümünde `pwhome` adlı bir WireGuard VPN arayüzü ekleyin. Load configuration kullanın. Güvenlik duvarı bölgesini, yönlendirmeyi ve Route Allowed IPs ayarını denetleyin. Varsayılan bir rota tüm evi etkileyebilir. |
| `keenetic` | WireGuard ile [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html). Other connections → WireGuard bölümünde Import from a file seçin. [Tünel üzerinden internet erişimini](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) ve bağlantı önceliklerini denetleyin. |
| `mikrotik` | `wg-import config-file` ile [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/). `home.conf` dosyasını Files içine yükleyin, ardından `steps.txt` içindeki içe aktarma komutunu kullanın. İçe aktardıktan sonra yüklenen dosyayı silin. Arayüz adresini, rotaları, güvenlik duvarını ve kaynak NAT ayarını denetleyin. Yalnızca içe aktarmak TV'yi yönlendirmez. |
| `asus-merlin` | WireGuard Client ile [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog). VPN → VPN Client bölümünde WireGuard seçin, dosyayı içe aktarın ve VPN Director içinde cihaz kuralını ayarlayın. |
| `gl-inet` | [GL.iNet firmware 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). VPN → WireGuard Client bölümünde elle bir profil ekleyin ve dosyayı yükleyin. VPN Dashboard içinde profili ve cihazları seçin. |
| `fritzbox` | [WireGuard sağlayıcı içe aktarma destekli FRITZ!OS](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). Internet → Permit Access → VPN (WireGuard) bölümünde bir ağ bağlantısı ekleyin. Uzak taraf için mevcut bir yapılandırma seçin ve dosyayı içe aktarın. Hangi cihazların kullanacağını denetleyin. |

## Denetleme ve geri alma

Etkinleştirmeden önce DNS, IPv6 ve tünel koptuğunda trafiği engelleme seçeneğini denetleyin. Aksi halde yönlendirici trafiği doğrudan gönderebilir. Mümkünse tek bir cihazla başlayın. [Adresini denetleyin](check-connection.tr.md) ve VPN sunucusunun bağlantısını kestiğinizde yeni bir sayfanın artık açılmadığını doğrulayın.

Geri almak için yeni cihaz kuralınızı silin, yeni profili kapatıp silin, ardından ilk rotaları, güvenlik duvarını ve DNS ayarlarını geri yükleyin. OpenWrt'te `ifdown pwhome` yalnızca o adla oluşturduğunuz arayüzü durdurur. OpenClash'i durdurun ve önceki dosya ile modu geri yükleyin. MikroTik'te kapatmadan önce arayüz adını denetleyin. Tam yedeği geri yüklemek sonraki değişiklikleri de geri alır ve yönlendiriciyi yeniden başlatır. Önce `steps.txt` içindeki ayrı adımları okuyun.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
