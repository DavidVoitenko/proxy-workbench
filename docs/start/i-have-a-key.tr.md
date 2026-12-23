---
layout: guide
lang: tr
title: "Deneyimli kullanıcılar için: kendi sunucunuzu bağlayın"
description: "Kendi sunucunuzdan veya VLESS, Shadowsocks ve Trojan bağlantılarından birini yapıştırıp bağlanın."
entrance: expert
order: 30
---

# Deneyimli kullanıcılar için: kendi sunucunuzu bağlayın

[English](i-have-a-key.md)

Başlamak için buna ihtiyacınız yok: [tek düğme](connect.tr.md) kendi başına ücretsiz sunucular bulur. VPN mi satın aldınız? O VPN'in uygulamasını kullanın. Bu sayfa kendi sunucusunu işletenler içindir.

A sunucudan `vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://` veya `wireguard://` ile başlayan bir bağlantı alırsınız. `https://` ile başlayan bir bağlantı aynı anda birkaç sunucu getirebilir. Henüz sunucunuz yok mu? [Uygulama sizin için kurar](own-server.tr.md).

**Size gereken düğme: Denetle ve bağlan**

## Ne yapmalısınız

1. Satırın tamamını, ilk harfinden son harfine kadar kopyalayın.
2. Proxy Workbench'i açın ve soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. **Kendi proxy’m var** düğmesine basın. Açılan alana sunucu bağlantıları da yazılabilir.
4. Satırı yapıştırın. Uygulama ne olduğunu anladığını size söyler.
5. **Denetle ve bağlan** düğmesine basın. İlk seferinde uygulama eksik bir parçasını da indirir; yaklaşık 20 MB'tır.
6. **Bağlandınız** yazısını görünce daha önce açılmayan siteyi açın.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Yapıştırılmış bağlantının ve Denetle ve bağlan düğmesinin bulunduğu alan" width="440">

**Bilmeniz gereken bir şey var.** Sunucunuzun barındırma şirketi trafiğin nereye gittiğini görür. Bağlantı sunucunuzu açar; bunu kendinize saklayın.

## Birden fazla sunucu

- İstediğiniz kadar sunucu ekleyebilirsiniz. Uygulama en hızlısını kullanır, çalışmazsa diğerine geçer.
- Kendi sunucularınız her zaman ücretsiz sunuculardan önce kullanılır.
- Sunucu bildiriyorsa `https://` bağlantısında kalan veri miktarı ve bitiş tarihi de görünür.
- Sunucuları telefona aktarmak için [Android](phone-android.tr.md) veya [iPhone](phone-iphone.tr.md) sayfasına bakın.

## İşe yaramadıysa

- **Uygulama satırı tanımıyor.** Bir bölümü eksik olabilir. Yeniden kopyalayın.
- **Dosya veya kare kodlu bir resim var.** Android telefonda **Daha fazla**, ardından **Kendi proxy’m** ve **QR kodu tara** düğmelerine basın. Bilgisayarda bağlantıyı metin olarak yapıştırın. Adı `.pwopen` ile biten dosyayı aynı yerden açabilirsiniz: **Başka neler uygun?**, ardından **Dosyayı aç** düğmesine basın.
- **Hiçbir sunucu yanıt vermedi.** Sunucu kapalı veya burada engellenmiş olabilir. Barındırma şirketinin panelinden kontrol edin ya da [yeniden kurun](own-server.tr.md).
- **Sunucu bağlantınıza izin vermedi.** Bağlantının süresi dolmuş. Sunucudan yenisini alın.
- **Kullanıcı adı ve parolası olan bir proxy'niz var.** [Kendi proxy'm üzerinden bağlanın](own-proxy.tr.md) sayfasına bakın.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
