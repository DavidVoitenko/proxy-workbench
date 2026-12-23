---
layout: guide
lang: tr
title: "Telegram'ı yeniden açın"
description: "Uygulama çalışırken Telegram mesajlarını sunucu ve hesap olmadan etkinleştirin."
entrance: open
order: 6
---

# Telegram'ı yeniden açın

[English](telegram.md)

Bilgisayarda sunucu gerekmez. Uygulama Telegram'ı kendi sitesinin kullandığı adres üzerinden taşır; başkasının sunucusu kullanılmaz. İnternet sağlayıcınız bu adresi görebilir. Telegram mesajlarınızı her zamanki gibi kendisi şifreler. Bu yöntem mesajlar içindir. Aramalar için [tek düğmeyle bağlanın](connect.tr.md) ve [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini açın.

**İhtiyacınız olan düğme: Telegram için aç**

## Bilgisayarda

1. Proxy Workbench'i açıp soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Tüm yöntemler ve ayarlar** düğmesine, ardından **Ücretsiz yollar: sunucusuz, Telegram** ve **Telegram** seçeneklerine basın.
3. **Telegram için aç** düğmesine basın. Düğmenin adı **Telegram’da aç** olur.
4. **Telegram’da aç** düğmesine basın. Tarayıcı Telegram'ı açmak için izin isterse onaylayın.
5. Telegram, `127.0.0.1` adresli proxy sunucusu hakkında küçük bir pencere gösterir. Bu sizin bilgisayarınızdır. **Proxy'ye bağlan** düğmesine basın.
6. Birkaç saniye içinde sohbetleriniz güncellenmeye başlar.

<img src="../assets/screenshots/open/telegram-on.webp" alt="Telegram açık ve Telegram'da aç düğmesi görünüyor" width="440">

**Bilmeniz gereken bir şey var.** Proxy Workbench sizden Telegram hesabınızın kodunu veya parolasını istemez.

Telegram'ı kullanırken uygulamayı çalışır durumda tutun. Tarayıcıdaki sayfasını kapatabilirsiniz; uygulamadan çıkana kadar çalışır. Mac'te saat yanındaki menüden, Windows'ta Başlat menüsündeki **Proxy Workbench'ten çık** seçeneğiyle çıkabilirsiniz. Uygulamayı her başlattığınızda burada yeniden açın. Bu yalnızca bu bilgisayardaki Telegram içindir.

## Android telefonda

1. [Workbench VPN](phone-android.tr.md) uygulamasını açıp **Bağlan** seçeneğine dokunun.
2. **Bağlandı** yazmasını bekleyip altındaki satıra bakın. Bir ülke adı görünüyor mu? Telegram sunucu üzerinden çalışır; uygulamayı açın.
3. Satırda **Sunucusuz** mu yazıyor? Diğer siteler açılabilir ama Telegram açılmayabilir. **Ülkeler** seçeneğine dokunup bir ülke seçin ve yeniden bağlanın; uygulama artık yalnızca sunucuları kullanır.

iPhone'da [bu üç yoldan birini](phone-iphone.tr.md) kullanın.

## Artık ihtiyacınız kalmadığında

Telegram'da **Ayarlar → Gelişmiş → Bağlantı türü** bölümünü açıp **Proxy'yi devre dışı bırak** seçeneğini seçin. Proxy Workbench'i silip bu adımı unutursanız Telegram o sunucuya bağlanmayı sürdürür ve bağlantı kuramaz.

## İşe yaramadıysa

- **Telegram bağlanıyor yazısında kalıyor.** Uygulamada **Kapat** düğmesine, ardından yeniden **Telegram için aç** ve **Telegram’da aç** düğmelerine basın.
- **Uygulamayı kapattıktan veya bilgisayarı yeniden başlattıktan sonra Telegram durdu.** Uygulamayı açın, aynı yere gidip **Telegram için aç** düğmesine yeniden basın. Telegram kendi kendine yeniden bağlanır. İsterseniz yukarıda anlatıldığı gibi proxy'yi kapatın.
- **Hiçbiri işe yaramıyor.** Ağınız Telegram'ın sitesini de engelliyor olabilir. Bu durumda [tek düğmeyle bağlanın](connect.tr.md).

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
