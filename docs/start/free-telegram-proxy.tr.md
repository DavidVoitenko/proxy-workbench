---
layout: guide
lang: tr
title: "Telegram için çalışan ücretsiz proxy"
description: "Telegram’ı yabancı sunucular olmadan yerel bir köprüyle, 3 saatte bir denetlenen yeni ücretsiz SOCKS5 proxy’lerle veya tek düğmeli VPN ile açın."
entrance: open
order: 7.5
---

# Telegram için çalışan ücretsiz proxy

[English](free-telegram-proxy.md)

Proxy Workbench’te üç yolunuz vardır: bilgisayarda üçüncü taraf sunucu olmadan yerel köprü, [sunucular sayfasından](https://proxyworkbench.com/servers.tr.html#links-proxies) veya uygulamadan denetlenmiş ücretsiz SOCKS5 proxy’ler ya da tam tek düğmeli VPN.

**İhtiyacınız olan düğme: Telegram için aç**

## 1. Bilgisayarda yerel köprü (üçüncü taraf sunucu olmadan)

Trafiği yabancılara göndermeden bilgisayarda mesajlaşmak için en iyisidir:

1. Proxy Workbench’i açın ve **İnternet** bölümünü seçin.
2. **Tüm yöntemler ve ayarlar → Ücretsiz yollar: sunucusuz, Telegram → Telegram** bölümünü açın.
3. **Telegram için aç**, ardından **Telegram’da aç** düğmesine basın.
4. Telegram’da **Proxy'ye bağlan** (`127.0.0.1`) düğmesine basın. Sohbet ederken Proxy Workbench’i açık tutun.

Tüm adımlar ve daha sonra nasıl kapatılacağı: [Telegram’ı yeniden açın](telegram.tr.md).

## 2. Denetlenmiş ücretsiz SOCKS5 proxy’ler

- **Canlı sayfadan:** [servers.html](https://proxyworkbench.com/servers.tr.html#links-proxies) sayfasını açın ve `proxies/socks5.txt` dosyasını kopyalayın (GitHub denetimleriyle 3 saatte bir güncellenir; GitHub açılmıyorsa **ayna** bağlantısını kullanın). Bir adresi Telegram’ın proxy ayarlarına yapıştırın.
- **Bilgisayar uygulamasında:** **Test → Diğer ayarlar** yolunu açın, **Proxy ne için gerekli?** altında **Telegram web sayfası** seçeneğini seçin ve **Bulun** düğmesine basın. Çalışan adreslerin listesi için **Kopyala** düğmesine basın veya **Geçit** (`127.0.0.1:8899`) seçeneğini açıp **Telegram Desktop’ta açın** düğmesine basın. [Çalışan ücretsiz proxy’ler bulun](find-free-proxies.tr.md) ve [Programım için tek adres](one-address.tr.md) sayfalarına bakın.
- **Android telefonda:** **Workbench VPN** içinde **Daha fazla → Ücretsiz proxy’ler → Proxy bul** bölümünü açın, **SOCKS5** ile filtreleyin, bir adresi kopyalayın ve Telegram’ın proxy ayarlarına yapıştırın.

## Telegram için ücretsiz proxy’ler hakkında dürüstçe

- **Sesli ve görüntülü aramalar:** **Telegram web sayfası** denetimi yalnızca herkese açık web sayfasını test eder, aramaları değil. Çoğu ücretsiz SOCKS5 proxy ve yerel ağ geçidi UDP taşımaz. Aramalar için tek düğmeyle bağlanın ve [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini açın (veya Android’de UDP geçiren bir sunucuyla **Workbench VPN** kullanın).
- **Kısa ömür:** ücretsiz proxy’ler hızla çalışmayı durdurur. Kullanmadan hemen önce yeniden denetleyin.
- **Güvenlik:** ücretsiz proxy’leri yabancılar işletir. Proxy Workbench sizden hiçbir zaman Telegram giriş kodunuzu veya parolanızı istemez ([Telegram FAQ](https://telegram.org/faq)). Telegram mesajlarınızı her zamanki gibi kendisi şifreler.
- **Kendi proxy’leriniz:** kendi SOCKS5 veya MTProto listeniz varsa [Kişisel SOCKS5 ve MTProto ayarlarını aktarma](../gateway/telegram-profile.md) sayfasına bakın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
