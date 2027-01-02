---
layout: guide
lang: tr
title: "Ne seçmeli: proxy, VPN, Tor veya DNS"
description: "VPN nedir, sağlayıcınız neyi görür ve her yöntem sağlayıcıdan, siteden ve sunucu sahibinden neyi gizler."
entrance: open
order: 4.5
---

# Ne seçmeli: proxy, VPN, Tor veya DNS

[English](vpn-proxy-tor-dns.md)

## VPN nedir ve sağlayıcı neyi görür

VPN, cihazınızdan başka bir bilgisayara, yani sunucuya giden şifreli bir yoldur. Siteler oradan açılır. İnternet sağlayıcınız sunucuya bağlandığınızı, ne zaman bağlandığınızı ve ne kadar veri gittiğini görür; hangi siteleri açtığınızı görmez. Açtığınız siteleri onun yerine sunucunun sahibi görür. Yani VPN sizi görünmez yapmaz: güveninizi sağlayıcıdan sunucunun sahibine taşır.

<!-- who-sees -->

## Kimden ne gizlenir

| Yöntem | Sağlayıcıdan: hangi siteleri açtığınız | Siteden: adresiniz | Sunucu sahibinden |
| --- | --- | --- | --- |
| Proxy | Genellikle gizlenmez | Kullanan programda gizlenir | Adresinizi ve siteleri görür |
| VPN | Gizlenir | Gizlenir | Adresinizi ve siteleri görür |
| Tor | Gizlenir | Gizlenir | Tek bir sahip ikisini birden görmez |
| Şifreli DNS | Yalnızca sorgular: sağlayıcı çoğu zaman siteyi yine anlayabilir | Gizlenmez | DNS hizmeti adresinizi ve sorduğunuz adları görür |

**Proxy.** Tek bir program, örneğin tarayıcı için aracıdır. Çoğu ücretsiz proxy şifreleme kullanmaz, bu yüzden sağlayıcınız siteleri de görür.

**VPN.** Tarayıcıyı veya tüm bilgisayarı bir sunucu üzerinden geçirir. [Tüm bilgisayar](whole-computer.tr.md) kapsanmadıkça tarayıcıdaki aramalar ve bazı programlar VPN dışından gidebilir.

**Tor.** Bağlantıyı farklı kişilerin birkaç sunucusundan geçirir. Yavaştır. Sağlayıcınız Tor kullandığınızı görebilir ve birçok site onun adreslerine şüpheyle yaklaşır. Son sunucu siteyi görür ama adresinizi görmez. [Uygulamada Tor](../vpn/tor-and-warp.md).

**Şifreli DNS.** Yalnızca “bu sitenin adresi nedir” sorusunu gizler ve yanıtın değiştirilmesini önler. Basit engellere karşı işe yarar ama VPN değildir.

Her yöntemde giriş yaptığınız anda site sizi tanır. `https://` ile sunucu sahibi sitenin adını görür, okuduğunuzu ve yazdığınızı görmez. Ücretsiz sunucular yabancılara aittir: bunlar üzerinden bankacılık yapmayın ve parola girmeyin. Daha fazlası: [Ne kadar güvenli?](is-it-safe.tr.md)

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
