---
layout: guide
lang: tr
title: "Kendi sunucumu veya proxy'mi kullanın"
description: "VPN hizmetinizden, bir arkadaşınızdan veya kendi sunucunuzdan gelen bağlantıyı yapıştırıp bağlanın."
entrance: expert
order: 30
---

# Kendi sunucumu veya proxy'mi kullanın

[English](i-have-a-key.md)

Bunu yapmak zorunda değilsiniz; uygulama kendi başına ücretsiz sunucular bulur. Kendi sunucunuz daha güvenilir ve güvenlidir, çünkü onu kimin işlettiğini bilirsiniz.

Bir VPN hizmetinden, arkadaşınızdan veya [kendi sunucunuzdan](own-server.tr.md) bir metin satırı alırsınız. `vless://`, `ss://`, `trojan://` gibi bir ifadeyle başlar. Bazıları buna anahtar der. `https://` ile başlayan bir bağlantı aynı anda birkaç sunucu içerebilir.

**Size gereken düğme: Ekle ve bağlan**

## Ne yapmalısınız

1. Satırın tamamını, ilk harfinden son harfine kadar kopyalayın.
2. Proxy Workbench'i açın ve soldan **Açık internet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) ve [güvenle açın](../download-warnings.md#if-your-system-warns-about-a-download).
3. **Kendi sunucum veya proxy'm** düğmesine basın. Büyük bir alan açılır.
4. Satırı yapıştırın. Uygulama ne olduğunu anladığını size söyler.
5. **Ekle ve bağlan** düğmesine basın. İlk seferinde uygulama eksik bir parçasını da indirir; yaklaşık 20 MB'tır.
6. **Bağlandınız** yazısını görünce daha önce açılmayan siteyi açın.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Yapıştırılmış bağlantının ve Ekle ve bağlan düğmesinin bulunduğu alan" width="440">

**Bilmeniz gereken bir şey var.** Sunucu sahibi hangi siteleri açtığınızı görebilir. Yalnızca güvendiğiniz kişi ve hizmetlerden gelen bağlantıları kullanın. Bu proje hiçbir şey satmaz. Size bağlantı vermek için SMS kodunuzu veya banka parolanızı isteyen kişi dolandırıcıdır.

## Birden fazla sunucu

- İstediğiniz kadar sunucu ekleyebilirsiniz. Uygulama en hızlısını kullanır, çalışmazsa diğerine geçer.
- Kendi sunucularınız her zaman ücretsiz sunuculardan önce kullanılır.
- Ücretli VPN hizmeti kalan veri miktarını ve bitiş tarihini iletiyorsa uygulama bunları gösterir.
- Sunucuları telefona aktarmak için [Android](phone-android.tr.md) veya [iPhone](phone-iphone.tr.md) sayfasına bakın.

## İşe yaramadıysa

- **Uygulama satırı tanımıyor.** Bir bölümü eksik olabilir. Yeniden kopyalayın.
- **Dosya veya kare kodlu bir resim var.** Telefonda tarama simgeli düğmeyi kullanın. Bilgisayarda bağlantıyı metin olarak isteyin.
- **Hiçbir sunucu yanıt vermedi.** Sunucu kapalı veya burada engellenmiş olabilir. Satıcıdan ya da arkadaşınızdan başka bir bağlantı isteyin.
- **Sunucu bağlantınıza izin vermedi.** Bağlantının süresi dolmuş veya ücreti ödenmemiş olabilir. Yeni bir bağlantı isteyin.
- **Kullanıcı adı ve parolası olan bir proxy'niz var.** [Kendi proxy'm üzerinden bağlanın](own-proxy.tr.md) sayfasına bakın.
