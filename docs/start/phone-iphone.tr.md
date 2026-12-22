---
layout: guide
lang: tr
title: "iPhone'u bağlayın: üç yol"
description: "Kendi sunucunuzla, bilgisayarınızdan ücretsiz sunucularla veya aynı Wi-Fi'de uygulama olmadan."
entrance: open
order: 3
---

# iPhone'u bağlayın: üç yol

[English](phone-iphone.md)

Kendi iPhone uygulamamız yok. Her şeyi bilgisayarınız hazırlar, iPhone da bir kodu tarar. Bilgisayar ve telefon aynı Wi-Fi ağına bağlı olmalı.

**Önce bilgisayarda:** Proxy Workbench'i açın, **Açık internet** bölümünü seçin, **Telefon bağla**, ardından **iPhone** seçeneğine basın. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) ve [güvenle açın](../download-warnings.md#if-your-system-warns-about-a-download).

| | Gerekenler | Ev dışındayken çalışır mı? |
| --- | --- | --- |
| [1. Kendi sunucumla](#1-kendi-sunucumla) | VPN hizmetinden, arkadaşınızdan veya kendi sunucunuzdan bir bağlantı | Evet |
| [2. Kendi sunucum olmadan](#2-kendi-sunucum-olmadan) | Hiçbir şey | Sunucular hâlâ çalışıyorsa |
| [3. Uygulama olmadan, bu Wi-Fi'de](#3-uygulama-olmadan-bu-wi-fide) | Açık kalacak bir bilgisayar | Hayır |

## 1. Kendi sunucumla

1. Bilgisayarda [bağlantıyı ekleyin](i-have-a-key.tr.md), ardından **Kendi sunucumla** seçeneğine basın. Bir kod görürsünüz.
2. iPhone kamerasını koda tutup sayfayı açın.
3. Bilgisayarda görünen numarayı yazıp **Al** düğmesine dokunun.
4. **Yükle** düğmesine dokunup uygulamayı App Store'dan indirin.
5. Sayfaya geri dönün ve uygulamanın adının yanındaki **Şuraya ekle** düğmesine dokunun.
6. Uygulamada bağlantıyı açın. iPhone VPN ayarına izin isteyince **İzin ver** düğmesine dokunun.
7. Daha önce açılmayan siteyi açın.

<img src="../assets/screenshots/open/phone-qr.webp" alt="Bilgisayarda iPhone için bir kod ve yazılacak numara görünüyor" width="440">

Bundan sonra telefon bilgisayar olmadan çalışır. Kod sunucunuzu açar, bu nedenle kodu yabancılara göstermeyin.

## 2. Kendi sunucum olmadan

1. Bilgisayarda **Kendi sunucum olmadan** seçeneğine basın.
2. **Sunucuları bul ve kodu göster** düğmesine basın. Bilgisayar ücretsiz sunucuları bulup denetler.
3. iPhone'da yukarıdaki 2–7. adımları uygulayın.

Bilgisayar açıkken ve ikisi aynı Wi-Fi ağındayken telefondaki liste yenilenir. Ev dışındayken telefon son listeyi kullanır; ücretsiz sunucular çabuk bozulur.

Bu sunucuları yabancılar işletir ve hangi siteleri açtığınızı görebilirler. Bu sunucular üzerinden parola yazmayın veya bankanızı açmayın.

## 3. Uygulama olmadan, bu Wi-Fi'de

1. Bilgisayarda **Bağlan** düğmesine basıp **Bağlandınız** yazısını bekleyin.
2. **Uygulama olmadan, bu Wi-Fi'de** seçeneğine basın. Bir kod görürsünüz.
3. iPhone ile kodu tarayın ve sayfadaki **Adresi kopyala** düğmesine dokunun.
4. iPhone'da **Ayarlar → Wi-Fi** bölümünü açın ve ağınızın yanındaki “i” işaretine dokunun.
5. En alttaki **Proxy'yi Yapılandır** seçeneğini açın, **Otomatik**'i seçin, adresi **URL** alanına yapıştırıp **Kaydet** düğmesine dokunun.
6. Sayfaya geri dönüp **Denetle** düğmesine dokunun.

Bu yol Safari'de ve uygulamaların çoğunda çalışır. Aramalar, oyunlar, e-posta ve bazı mesajlaşma uygulamaları bilgisayar üzerinden geçmez. Telegram'ın aynı sayfada kendi düğmesi vardır. Kod tek telefon içindir ve iki saat sonra kapanır.

**İşiniz bitince,** aynı yerde **Kapalı** seçeneğini belirleyin. Yoksa bilgisayar kapandığında siteler çok yavaş açılır veya hiç açılmaz.

## İşe yaramadıysa

- **Sayfa telefonda açılmıyor.** Telefonun aynı Wi-Fi ağında olduğunu denetleyin. Misafir ağı cihazların birbirine bağlanmasını engelleyebilir.
- **Ülkenizin App Store'unda uygulama yok.** Bilgisayarda **Başka uygulama seç** düğmesine basın.
- **Uygulama hemen para istiyor.** Geliştiricinin adını sayfadaki adla karşılaştırın; benzer adla sahte uygulamalar olabilir. Güvenilir uygulamaların bazıları da ücretlidir, bu yüzden başka birini seçin.
- **Telefon bağlı ama siteler açılmıyor.** Kodu yeniden gösterip yeni bir liste aktarın veya üçüncü yolu deneyin.
- **Kendi sunucunuz uyumlu değil.** Bilgisayar nedenini söyler. Başka bir uygulama veya sunucu seçin.
- **Bilgisayarınız yok.** Bu uygulamalardan birini yükleyip VPN hizmetinizden gelen bağlantıyı yapıştırın: Happ, Streisand, Karing, Hiddify veya Shadowrocket.

Bu uygulamaları başkaları yapar; bu proje onları denetlemez. Üç yolu da gerçek iPhone olmadan denedik.
