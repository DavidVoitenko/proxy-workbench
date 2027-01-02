---
layout: guide
lang: tr
title: "Telegram'ı yeniden açın"
description: "Uygulama çalışırken Telegram mesajlarını sunucu ve hesap olmadan etkinleştirin."
entrance: open
order: 7
---

# Telegram'ı yeniden açın

[English](telegram.md)

Proxy Workbench, MTProto ve SOCKS5 için `127.0.0.1` üzerinde yerel bir web proxy başlatır. Kendi sunucunuza ihtiyacınız yoktur. Proxy, `web.telegram.org` adresindeki resmi web girişine TLS WebSocket bağlantısı kullanır ([Telegram transports](https://core.telegram.org/mtproto/mtproto-transports)). Sunucusuz engel aşma çalışıyorsa web bağlantısı onun üzerinden geçer.

**Adresinizi kim görür?** Bu mod Telegram’a doğrudan bağlanabilir. Bir web adresi başarısız olursa proxy diğer Telegram adreslerini dener. Bağlı bir VPN’i kullanmadan önce bir Telegram veri merkezine doğrudan bağlanmayı deneyebilir. İnternet sağlayıcınız gidilen adresi, Telegram ise IP adresinizi görebilir. Adresinizi gizlemeniz veya arama yapmanız gerekiyorsa bu proxy’yi kapalı bırakın, [VPN’e bağlanın](connect.tr.md) ve [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini açın.

Denetlenmiş bir SOCKS5 adresi için [Telegram için çalışan ücretsiz proxy](free-telegram-proxy.tr.md) sayfasına bakın. Başka bir uygulama için sunucu proxy’si arıyorsanız [WhatsApp](whatsapp.tr.md) veya [Signal](signal.tr.md) sayfasına bakın.

**İhtiyacınız olan düğme: Telegram için aç**

## Bilgisayarda

1. Proxy Workbench'i açıp soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Tüm yöntemler ve ayarlar** düğmesine, ardından **Ücretsiz yollar: sunucusuz, Telegram** ve **Telegram** seçeneklerine basın.
3. **Telegram için aç** düğmesine basın. Düğme **Telegram’da aç** olduğunda yeniden basın.
4. Telegram, `127.0.0.1` adresli proxy sunucusu hakkında küçük bir pencere gösterir. Bu sizin bilgisayarınızdır. **Proxy'ye bağlan** düğmesine basın.
5. Birkaç saniye içinde sohbetleriniz güncellenmeye başlar.

<img src="../assets/screenshots/open/telegram-on.tr.webp" alt="Telegram açık ve Telegram'da aç düğmesi görünüyor" width="440">

**Bilmeniz gereken bir şey var.** Proxy Workbench sizden Telegram hesabınızın kodunu veya parolasını asla istemez.

Telegram'ı kullanırken uygulamayı çalışır durumda tutun. Tarayıcıdaki sayfasını kapatabilirsiniz; uygulamadan çıkana kadar çalışır. Mac'te saatin yanındaki menüden, Windows'ta Başlat menüsündeki **Quit Proxy Workbench** seçeneğiyle çıkabilirsiniz. Uygulamayı her başlattığınızda burada yeniden açın. Bu yalnızca bu bilgisayardaki Telegram içindir.

## Android telefonda

1. [Workbench VPN](phone-android.tr.md) uygulamasını açıp **Bağlan** seçeneğine dokunun.
2. **Bağlandı** yazmasını bekleyip altındaki satıra bakın. Bir ülke adı görünüyor mu? Telegram sunucu üzerinden çalışır; uygulamayı açın.
3. Satırda **Sunucusuz** mu yazıyor? Diğer siteler açılabilir ama Telegram açılmayabilir. **Ülkeler** seçeneğine dokunup bir ülke seçin ve yeniden bağlanın; uygulama artık yalnızca sunucuları kullanır.

iPhone'da [bu üç yoldan birini](phone-iphone.tr.md) kullanın.

## Artık ihtiyacınız kalmadığında

Telegram'da **Ayarlar → Gelişmiş → Bağlantı türü** bölümünü açıp **Proxy'yi devre dışı bırak** seçeneğini seçin. Proxy Workbench'i silip bu adımı unutursanız Telegram o sunucuya bağlanmayı sürdürür ve bağlantı kuramaz.

## İşe yaramadıysa

- **Bir sohbet açılırken diğeri bağlanıyor yazısında kalıyor.** Telegram birden fazla adres kullanır. Bir sonraki denemeyi bekleyin ve yeni mesajların gelip gelmediğini kontrol edin. Gelmezse Telegram’da proxy’yi devre dışı bırakın ve VPN’i deneyin.
- **Telegram bağlanıyor yazısında kalıyor.** Uygulamada **Kapat** düğmesine, ardından yeniden **Telegram için aç** ve **Telegram’da aç** düğmelerine basın.
- **Uygulamayı kapattıktan veya bilgisayarı yeniden başlattıktan sonra Telegram durdu.** Uygulamayı açın, aynı yere gidip **Telegram için aç** düğmesine yeniden basın. Telegram kendi kendine yeniden bağlanır. İsterseniz yukarıda anlatıldığı gibi proxy'yi kapatın.
- **Hiçbiri işe yaramıyor.** Ağınız Telegram'ın sitesini de engelliyor olabilir. Bu durumda [tek düğmeyle bağlanın](connect.tr.md).

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
