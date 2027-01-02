---
layout: guide
lang: tr
title: "Kendi sunucunuzu bağlayın"
description: "Kendi sunucunuzun bağlantısını (VLESS, Shadowsocks, Trojan ve diğerleri) yapıştırıp bağlanın."
entrance: expert
order: 30
---

# Kendi sunucunuzu bağlayın

[English](i-have-a-key.md)

Başlamak için buna ihtiyacınız yok: [tek düğme](connect.tr.md) kendi başına ücretsiz sunucular bulur. VPN mi satın aldınız? O VPN'in uygulamasını kullanın. Bu sayfa kendi sunucusunu işletenler içindir.

Sunucudan `vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://` veya `wireguard://` ile başlayan bir bağlantı alırsınız. `https://` ile başlayan bir bağlantı aynı anda birkaç sunucu getirebilir. Henüz sunucunuz yok mu? [Uygulama sizin için kurar](own-server.tr.md).

**Size gereken düğme: Denetleyin ve bağlanın**

## Ne yapmalısınız

1. Satırın tamamını, ilk harfinden son harfine kadar kopyalayın.
2. Proxy Workbench'i açın ve soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. **Kendi proxy’m var** düğmesine basıp satırı yapıştırın. Alana sunucu bağlantıları da yazılabilir; uygulama neyi tanıdığını söyler.
4. **Denetleyin ve bağlanın** düğmesine basın.
5. **Bağlandınız** yazısını görünce daha önce açılmayan siteyi açın.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Yapıştırılmış bağlantının ve Denetleyin ve bağlanın düğmesinin bulunduğu alan" width="440">

**Bilmeniz gereken bir şey var.** Sunucunuzun barındırma şirketi trafiğin nereye gittiğini görür. Bağlantı sunucunuzu açar; kimseyle paylaşmayın.

## Birden fazla sunucu

- İstediğiniz kadar sunucu ekleyebilirsiniz. Uygulama en hızlısını kullanır, çalışmazsa diğerine geçer.
- Kendi sunucularınız her zaman ücretsiz sunuculardan önce kullanılır.
- Sunucu bildiriyorsa `https://` bağlantısında kalan veri miktarı ve bitiş tarihi de görünür.
- Sunucuları telefona aktarmak için [Android](phone-android.tr.md) veya [iPhone](phone-iphone.tr.md) sayfasına bakın.

## İşe yaramadıysa

- **Uygulama satırı tanımıyor.** Bir bölümü eksik olabilir. Yeniden kopyalayın.
- **Dosya veya kare kodlu bir resim var.** Android telefonda **Daha fazla**, ardından **Kendi sunucum veya proxy** ve **QR kodu tara** düğmelerine dokunun. Bilgisayarda **Sunucu QR kodunu oku** bölümünü açın. En fazla 8 MB ve 16 megapiksel boyutunda tek bir PNG, JPEG veya WebP resmi seçin ya da **Kamerayı kullan** düğmesine basın. **Okumayı durdur** kamerayı kapatır. Devam etmeden önce alandaki bağlantıyı kontrol edin. Adı `.pwopen` ile biten dosyayı aynı yerden açabilirsiniz: telefonda **Dosya aç** düğmesine, bilgisayarda **Başka neler uygun?**, ardından **Dosyayı açın** düğmesine basın.
- **Hiçbir sunucu yanıt vermedi.** Sunucu kapalı veya burada engellenmiş olabilir. Barındırma şirketinin panelinden kontrol edin ya da [yeniden kurun](own-server.tr.md).
- **Sunucu bağlantınıza izin vermedi.** Bağlantının süresi dolmuş. Sunucudan yenisini alın.
- **Kullanıcı adı ve parolası olan bir proxy'niz var.** [Kendi proxy'm üzerinden bağlanın](own-proxy.tr.md) sayfasına bakın.

Olmadı mı? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
