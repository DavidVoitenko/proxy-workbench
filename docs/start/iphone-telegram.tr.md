---
layout: guide
lang: tr
title: "Telegram Mini App ile iPhone'da ücretsiz VPN"
description: "Tek dokunuşluk iPhone sayfamız Safari'de ve Telegram içinde nasıl çalışır, VPN uygulamasından önce neden Safari açılır ve Telegram engelliyse ne yapılır."
entrance: open
order: 14.8
---

# Telegram Mini App ile iPhone'da ücretsiz VPN

[English](iphone-telegram.md)

Telegram tek başına iPhone'da VPN açamaz: Apple buna yalnızca yüklü uygulamalar için izin verir. Üstelik bir Telegram Mini App başka bir uygulamayı doğrudan başlatamaz, çünkü Telegram yalnızca normal `http` ve `https` bağlantılarını açmasına izin verir.

[iPhone VPN sayfamız](https://proxyworkbench.com/iphone.tr.html) hem doğrudan Safari'de hem de bir sunucu veya bot arka ucu olmadan Telegram Mini App olarak çalışır.

## Nasıl bağlanılır

1. [iPhone VPN sayfasını](https://proxyworkbench.com/iphone.tr.html) açın (ya da yayımlandığında Telegram içindeki proje botundan açın).
2. **Karing**, **Hiddify** veya **Happ** seçin ve henüz kurulu değilse App Store'dan yükleyin.
3. Bir ülke seçin (kendi ülkenizden kaçının) veya **All countries** seçeneğinde bırakın.
4. **Add to Karing** (veya seçtiğiniz uygulama) düğmesine dokunun.
   - **Safari** içinde tarayıcı uygulamayı hemen açmak için sorar.
   - **Telegram** içinde önce tek düğmeli Safari açılır. Orada **Open** düğmesine dokunun ve çıkan onayda kabul edin.
5. Uygulamada abonelik eklemeyi onaylayın ve bağlan düğmesine basın. İlk seferde iPhone VPN yapılandırmasına izin vermenizi ister: **İzin Ver** seçeneğine dokunun ve parolanızı girin.

Her uygulama için adım adım ekran görüntüleri ve sorun giderme bilgileri için [iPhone'da bilgisayarsız ücretsiz VPN](iphone-without-computer.tr.md), [beş ücretsiz uygulama tablosu](iphone-apps.tr.md) ve [iPhone yöntem seçicisi](iphone.tr.md) sayfalarına bakın.

## Güvenlik ve gizlilik

- Ücretsiz sunucuları yabancılar işletir ve hangi siteleri açtığınızı görebilir. Bunlar üzerinden parola girmeyin ve bankanızı açmayın.
- **Uygulamaları başkaları geliştirir.** App Store'da geliştirici adını doğrulayın (Karing için Supernova Nebula LLC, Hiddify için Holistic Resilience, Happ için Flyfrog LLC).
- **Telegram'dan hiçbir veri okunmaz.** Sayfamız `telegram.org` üzerinden hiçbir dış betik yüklemez. Telegram içinde açıldığında Telegram başlatma verilerini (ad, hesap kimliği ve dil) sayfa adresinden hemen siler, asla okumaz ve projeye hiçbir şey göndermez. Her web sitesinde olduğu gibi, sayfa ve sunucu listesi yüklenirken GitHub IP adresinizi görür.

## Telegram açılmıyor mu?

Telegram'ın kendisi engelliyse bir Mini App yüklenemez. [iPhone VPN sayfasını](https://proxyworkbench.com/iphone.tr.html) doğrudan Safari'de açın ya da ücretsiz SOCKS5 proxy'ler ve masaüstü yerel köprüsü için [Telegram için çalışan ücretsiz proxy](free-telegram-proxy.tr.md) sayfasına bakın.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
