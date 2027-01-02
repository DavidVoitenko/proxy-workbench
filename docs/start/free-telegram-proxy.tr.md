---
layout: guide
lang: tr
title: "Telegram için çalışan ücretsiz proxy"
description: "Telegram’da kontrol edilmiş bir SOCKS5 veya MTProto proxy’si açın, bilgisayarınızda yerel köprü kullanın ya da VPN’e bağlanın."
entrance: open
order: 7.5
---

# Telegram için çalışan ücretsiz proxy

[English](free-telegram-proxy.md)

## Telegram’da proxy açma

1. [Telegram için ücretsiz proxy’ler](https://proxyworkbench.com/telegram-proxy.tr.html) sayfasına gidin. Listenin ne zaman kontrol edildiğine bakın.
2. **Telegram’da aç** düğmesine basın ve uygulamada **Proxy’ye Bağlan** ile onaylayın. Uygulama açılmazsa **t.me üzerinden aç** seçeneğini deneyin.
3. Yedek adresleri kaydetmek için bunun yerine **Tek tek ekle** düğmesini kullanın. Her basışta mevcut en hızlı üç proxy’den biri açılır. Telegram’da onaylayıp bir sonraki için sayfaya dönün. Aynı anda yalnızca bir proxy etkindir.

Proxy sahibi IP adresinizi ve ne zaman bağlandığınızı görebilir. Telegram mesajlarınızı şifrelediği için proxy sahibi bunları okuyamaz. Giriş kodunuzu kimseyle paylaşmayın.

Bir MTProto proxy’si bir kanalın tanıtımını yapıyorsa kanal sohbet listenizde görünür. Giriş yapmadan önce bunu kontrol edemeyiz. Proxy’yi değiştirebilir veya kapatabilirsiniz.

## Mesajlar artık gelmiyorsa

Telegram’ın proxy ayarlarından kayıtlı bir yedek adres seçin. İsterseniz sayfaya dönüp **Sonraki** düğmesine basın, yeni adresi açın ve tekrar onaylayın. Hiçbiri yanıt vermiyorsa daha yeni bir liste olup olmadığını görmek için sayfayı yenileyin veya aşağıdaki yerel köprüyü deneyin.

## Proxy’yi kapatma veya kaldırma

Telefonda **Ayarlar → Veri ve Depolama → Proxy Ayarları** yolunu izleyin. Telegram Desktop’ta **Ayarlar → Gelişmiş → Bağlantı Türü** bölümünü açın.

**Proxy Kullan** seçeneğini kapatın veya **Proxy’yi Devre Dışı Bırak** düğmesine basın. Kayıtlı bir adresi kaldırmak için adresin menüsünü açıp **Sil** düğmesine basın. Diğer uygulamaların ayarları değişmez.

## Listeyi nasıl kontrol ediyoruz?

GitHub’da çalışan program Telegram’ın ilk isteğini her SOCKS5 veya MTProto proxy’si üzerinden en az 10 saniye arayla iki kez gönderir. Sayfada en fazla 20 adres ve her adres için iki yanıt süresinden uzun olanı gösterilir. Kendi ağınızda sonuçlar değişebilir. Kontrol, hesaba giriş yapılmadan önce sona erer. Program aramaları test etmez ve sunucunun kimliğini doğrulamaz.

Herkese açık listeleri [monosans/proxy-list](https://github.com/monosans/proxy-list) ([MIT](https://github.com/monosans/proxy-list/blob/main/LICENSE)) ve [0xRadikal/Free-Telegram-Proxy](https://github.com/0xRadikal/Free-Telegram-Proxy) ([MIT](https://github.com/0xRadikal/Free-Telegram-Proxy/blob/main/LICENSE)) projelerinden alıyoruz.

## Bilgisayarda yerel köprü (üçüncü taraf sunucu olmadan)

Bilgisayarda trafiğinizi başkalarının sunucularından geçirmeden mesajlaşmak için en uygun yöntem budur.

1. Proxy Workbench’i açın ve **İnternet** bölümünü seçin.
2. **Tüm yöntemler ve ayarlar → Ücretsiz yollar: sunucusuz, Telegram → Telegram** bölümünü açın.
3. **Telegram için aç**, ardından **Telegram’da aç** düğmesine basın.
4. Telegram’da **Proxy’ye Bağlan** (`127.0.0.1`) düğmesine basın. Sohbet ederken Proxy Workbench’i açık tutun.

Tüm adımlar ve köprüyü kapatma talimatları için [Telegram’ı yeniden kullanma](telegram.tr.md) kılavuzuna bakın.

## SOCKS5 proxy’leri bulmanın diğer yolları

Bu listeler web sayfalarına erişim testlerine dayanır. Proxy’yi Telegram’da da denemeniz gerekir.

- **Sunucular sayfasında** [servers.tr.html](https://proxyworkbench.com/servers.tr.html#links-proxies) bağlantısını açın ve `proxies/socks5.txt` dosyasını kopyalayın. GitHub’daki kontroller dosyayı 3 saatte bir günceller. GitHub açılmıyorsa **ayna** bağlantısını kullanın. Bir adresi Telegram’ın proxy ayarlarına yapıştırın.
- **Bilgisayar uygulamasında:** **Test → Diğer ayarlar** bölümünü açın, **Proxy ne için gerekli?** altında **Telegram web sayfası** seçeneğini seçin ve **Bulun** düğmesine basın. Çalışan adreslerin listesi için **Kopyala** düğmesine basın veya **Geçit** (`127.0.0.1:8899`) seçeneğini açıp **Telegram Desktop’ta açın** düğmesine basın. [Çalışan ücretsiz proxy’ler bulun](find-free-proxies.tr.md) ve [Programım için tek adres](one-address.tr.md) sayfalarına bakın.
- **Android telefonda:** **Workbench VPN** içinde **Daha fazla → Ücretsiz proxy’ler → Proxy bul** bölümünü açın, **SOCKS5** ile filtreleyin, bir adresi kopyalayın ve Telegram’ın proxy ayarlarına yapıştırın.

## Telegram için ücretsiz proxy’ler hakkında bilmeniz gerekenler

- **Sesli ve görüntülü aramalar:** **Telegram web sayfası** denetimi yalnızca herkese açık web sayfasını test eder, aramaları değil. Ücretsiz SOCKS5 proxy’lerinin çoğu ve yerel ağ geçidi UDP trafiğini desteklemez. Aramalar için tek düğmeyle bağlanın ve [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini açın (veya Android’de UDP trafiğini destekleyen bir sunucuyla **Workbench VPN** kullanın).
- **Kısa ömür:** ücretsiz proxy’ler kısa sürede devre dışı kalabilir. Kullanmadan hemen önce yeniden denetleyin.
- **Güvenlik:** ücretsiz proxy’leri yabancılar işletir. Proxy Workbench sizden hiçbir zaman Telegram giriş kodunuzu veya parolanızı istemez ([Telegram SSS](https://telegram.org/faq)). Telegram mesajlarınızı her zamanki gibi kendisi şifreler.
- **Kendi proxy’leriniz:** kendi SOCKS5 veya MTProto listeniz varsa [Kişisel SOCKS5 ve MTProto ayarlarını aktarma](../gateway/telegram-profile.md) sayfasına bakın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
