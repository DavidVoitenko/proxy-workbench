---
layout: guide
lang: tr
title: "Telegram ile iPhone’da VPN kurulumu"
description: "Bir bottan profil veya QR kodu alın, kurulum sayfasını Safari’de açın ya da tanıdığınız birinin paylaştığı sunucuyu ekleyin."
entrance: open
order: 14.8
---

# Telegram ile iPhone’da VPN kurulumu

[Telegram · @ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot)

[English](iphone-telegram.md)

[Mini App](https://t.me/ProxyWorkbenchBot?startapp) uygulamasını açın veya `/start` gönderip **iPhone**’a dokunun. `/iphone` komutu kartı doğrudan açar. Telegram açılmıyorsa Safari’de [iPhone sayfasını](https://proxyworkbench.com/iphone.tr.html) açın.

## Üç adımda ücretsiz VPN

1. **1. Uygulamayı yükle** seçeneğine dokunun. App Store’dan ücretsiz **sing-box** uygulamasını yükleyin.
2. Telegram’a dönüp **2. sing-box uygulamasına ekle** seçeneğine dokunun. Sayfa Telegram içinde kalırsa tarayıcı menüsünü açıp **Safari’de Aç** seçeneğini seçin. **sing-box uygulamasına ekle** düğmesine dokunun, Safari’nin uygulamayı açmasına izin verin ve içe aktarmayı onaylayın. sing-box’ta **Import**, ardından **Create** düğmesine dokunun.
3. İlk seferde sing-box’ta **Install Network Extension**, ardından **İzin Ver** düğmesine dokunun ve iPhone parolanızı girin. Yeni profili seçin ve ▶︎ düğmesine dokunun. Uygulama sunucuları kendiliğinden değiştirir. VPN’i kapatmak için de aynı anahtarı kullanın.

Mini App içinde tamamlanan adımları işaretlemek için adım numaralarına dokunun. Yeşil düğme sonraki adımı açar. VPN’i sing-box içinde açın.

**Belirli bir ülke mi lazım?** 2. adımdan önce **Ülke seçin** düğmesine dokunun veya `/country` gönderin. Son kontrolde en hızlı yanıt veren ülkeler en üstte görünür. Her ülkenin yanındaki sayı yanıt veren sunucu sayısını gösterir. Bir ülke adı veya kodu yazın. Ülkeyi seçip **sing-box uygulamasına ekle** düğmesine dokunun. Seçiminizi temizlemek için **Tüm ülkeler** seçeneğini belirleyin. Mini App’te bir ülkeyi bu cihazda favorilere eklemek için yıldıza dokunun; kaldırmak için tekrar dokunun.

Bot, kaç sunucunun yanıt verdiğini ve en son ne zaman kontrol edildiklerini gösterir; kontrol zamanı UTC olarak verilir. [Profil](iphone-auto-switch.tr.md) bu sunucuların bir bölümünü içerir. Liste bir günden eskiyse yenileyin. Bir ülke listeden kaybolursa başka bir ülke seçin veya daha sonra tekrar deneyin.

**Başka bir telefon mu kuruyorsunuz?** iPhone kartında **QR** düğmesine dokunun. İkinci telefonda kodu Kamera uygulamasıyla tarayın ya da sing-box’ta **New Profile** → **Scan QR Code** yolunu izleyin. Açıklamadaki adresi uzak profil olarak da ekleyebilirsiniz. Dosya tüm ülkeler için `iphone.json`, tek bir ülke için `servers/CC.json` adını taşır.

**Bağlanamıyor musunuz?** **Çalışmıyor mu?** düğmesine dokunun veya `/help` gönderin ve adımları tek tek deneyin. [Kılavuza](it-does-not-work.tr.md) bakın veya [diğer iPhone uygulamalarını](iphone-without-computer.tr.md) deneyin.

Adresleri karşılaştırmak için `/check` kullanın. Bağlanmadan önce ilk satıra dokunun, sing-box’ta VPN’i açın ve ikinci satırı kontrol edin. Yalnızca adresin değişmesi VPN’in açık olduğunu kanıtlamaz. `/proxy` komutu yalnızca Telegram için bir proxy sunar; Telegram içinde onaylayın. Kapatmak için Telegram’ın proxy ayarlarını açın.

**Arkadaşınıza anlatın** sohbet seçiciyi açar. Kartta yalnızca botun herkese açık bağlantısı bulunur; alıcıyı siz seçer ve göndermeden önce onaylarsınız. Diğer cihazlar için `/android` ve `/desktop` kullanın.

**Kanal nerede?** Haberler ve yeni sürümler [@ProxyWorkbench](https://t.me/ProxyWorkbench) Telegram kanalında paylaşılır. Bu bir bot değildir: bot kurulum yapar, kanal yalnızca haber yayımlar. Botun ilk ekranında (**Web sitesi** yanında) veya **Çalışıyor** düğmesine bastıktan sonra **Arkadaşınıza anlatın** yanında **Kanaldan haberler** seçeneğine dokunun. Mini App’te **Yardım** bölümünü açıp **Bizi internette bulun** kısmına bakın. `/links` komutu kanalı, [web sitesini](https://proxyworkbench.com/), GitHub, YouTube, TikTok ve Instagram’ı gösterir. Bir bağlantı yalnızca siz dokunduğunuzda açılır.

## Tanıdığınız birinin sunucusunu kullanma

Özel bir botun sahibi size ayrı ve tek kullanımlık bir davet kodu verir. Özel sohbette `/start`, bir boşluk ve bu kodu yazın. Yanıttaki sunucu bağlantısını kopyalayın. Karing’de **Add Profile** ve **Import From Clipboard** seçeneklerini seçin ya da uygulamadan QR kodunu başka bir ekrandan tarayın. Bu bağlantı anahtarı içerir; gizli tutun ve bir web sitesine yapıştırmayın.

Bot, sahibinin bilgisayarı açıkken en fazla sekiz saat çalışır. Erişimden vazgeçmek için `/stop` gönderin; bu yeni sunucu yanıtlarını durdurur. Önceden aldığınız bir anahtarı yalnızca sunucu sahibi iptal edebilir. Kendi botunuzu çalıştırmak için [sahip kurulum kılavuzuna](../../packaging/community/telegram-bot.md) bakın.

## Gizlilik ve yardım

- Ücretsiz sunucuları tanımadığınız kişiler yönetir ve açtığınız siteleri görebilirler. Bu sunucular üzerinden parola girmeyin ve bankacılık işlemi yapmayın.
- Bu bot Telegram’ın sunucularında çalışır. Yanıt vermek için sohbet numaranızı ve dilinizi kullanır ve bir dakika boyunca istek sayacı tutar. **Çalışıyor** düğmesine dokunduğunuzda tekrar yıldız istememek için bunu sohbet menüsünde hatırlar. Bot sohbet kaydı tutmaz.
- Mini App, Telegram Web App betiğini `telegram.org` üzerinden yükler ve sunucu listelerini IP adresinizi görebilen GitHub’dan okur. Cloudflare IP adresinizi yalnızca siz **Kontrol** düğmesine dokunduğunuzda görür. Sonuçlar yalnızca açık pencerenin belleğinde kalır. Bot telefon numaranızı, parolanızı veya giriş kodunuzu hiçbir zaman istemez.
- Telegram açılmıyorsa [Safari](https://proxyworkbench.com/iphone.tr.html) veya [ücretsiz Telegram proxy kılavuzunu](free-telegram-proxy.tr.md) kullanın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
