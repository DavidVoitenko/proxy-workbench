---
layout: guide
lang: tr
title: "VPN Gate ve ücretsiz açık sunucular"
description: "Proxy Workbench VPN Gate aktarıcılarını içermez; kendi ücretsiz sunucu listemize nasıl bağlanacağınızı öğrenin."
entrance: open
order: 42
---

# VPN Gate ve ücretsiz herkese açık sunucular

[English](vpn-gate.md)

[VPN Gate](https://www.vpngate.net/) (Tsukuba Üniversitesi projesi) gibi ücretsiz gönüllü sunucular arıyorsunuz ya da bir VPN Gate `.ovpn` dosyasını Proxy Workbench'te açmaya çalışıyorsunuz.

Proxy Workbench, VPN Gate sunucularını **içermez** ve `.ovpn`, SoftEther, L2TP/IPsec veya MS-SSTP profillerini açamaz. Bunun yerine [canlı sunucular sayfasında](https://proxyworkbench.com/servers.tr.html) her 3 saatte bir yenilenen kendi ücretsiz herkese açık sunucu kataloğunu (VLESS, VMess, Shadowsocks, Trojan, Hysteria2 ve diğerleri) kullanır.

1. Proxy Workbench'i açın, **İnternet** bölümüne gidin ve **Bağlan** düğmesine basın. **Anladım, bağlanın** ile ücretsiz sunuculara bir kez izin verin.
2. Japonya veya başka bir ülke mi gerekiyor? **Ülke** düğmesine (Android'de: **Ülkeler**) basın, ülke adını veya `JP` yazın ve seçin ([Ülke seçin](choose-country.tr.md)).
3. Şu anda hangi ülkelerin yanıt verdiğini görmek için [sunucular sayfasına](https://proxyworkbench.com/servers.tr.html) bakın.
4. Özellikle VPN Gate'in SoftEther, OpenVPN veya L2TP/IPsec aktarıcılarına ihtiyacınız varsa bunları doğrudan [vpngate.net](https://www.vpngate.net/) adresinden indirin ve bu protokolleri destekleyen bir istemci kullanın.

Hem VPN Gate gönüllü aktarıcıları hem de bizim ücretsiz herkese açık sunucularımız hangi siteleri açtığınızı görebilen yabancılar tarafından işletilir. Bunları parola veya çevrimiçi bankacılık için asla kullanmayın ([Ne kadar güvenli?](is-it-safe.tr.md)).

## İşe yaramadıysa

- **`.ovpn` dosyası reddediliyor.** Proxy Workbench, OpenVPN veya SoftEther desteklemez. Yerleşik ücretsiz sunucularımızı kullanın ya da VPN Gate yapılandırmalarını kendi önerdiği istemcide açın.
- **İstediğiniz ülkede çalışan sunucu yok.** **Daha fazla ara** düğmesine (Android'de: **Aramaya devam et**) basın veya şu an yanıt veren yakın bir ülke seçin.
- **Her gün kararlı bir sunucuya ihtiyacınız var.** Ücretsiz herkese açık sunucular sık sık değişip kapanabilir; [kendi sunucunuzu](own-server.tr.md) kurmayı düşünebilirsiniz.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
