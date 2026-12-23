---
layout: guide
lang: tr
title: "iPhone'u bağlayın"
description: "Tek bir kodu tarayarak anahtarı bilgisayarınızdan iPhone'a aktarın."
entrance: open
order: 6
---

# iPhone'u bağlayın

[English](phone-iphone.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **3.3.3'ten yeni bir sürüm gerekiyor.** Sürüm numarası, uygulama sayfasının en altında yazar. [Sürümler listesinde](https://github.com/DavidVoitenko/proxy-workbench/releases) daha yenisi yoksa bu düğmeler uygulamaya henüz gelmemiş demektir.
<!-- {% endcomment %} -->

**iPhone, [anahtar](i-have-a-key.tr.md) olmadan bağlanamaz.** Proxy Workbench'in kendi iPhone uygulaması yoktur. Bilgisayarınız bir kod gösterir, App Store'dan yüklediğiniz bir uygulama da onu okur. Ondan sonra telefon bilgisayar olmadan çalışır.

**Size gereken düğme: QR kodunu göster**

## Ne yapmalısınız

1. iPhone'a [aşağıdaki listeden](#hangi-uygulamayı-yüklemeli) bir uygulama yükleyin. Geliştiricinin adını karşılaştırın: birbirine çok benzeyen uygulamalar var.
2. Bilgisayarda Proxy Workbench'i açın. **Açık internet** bölümünü, ardından **Telefon ve diğer kişiler** ve **Telefon bağla** başlıklarını seçin.
3. **Telefondaki uygulama** alanında, iPhone listesinden aynı uygulamayı seçin. **Anahtar** alanında kendi anahtarınızı seçin.
4. **QR kodunu göster** düğmesine tıklayın. Siyah beyaz bir kare çıkar.
5. Telefonda uygulamayı açın, artı işaretine dokunun ve kod taramayı seçin. Kamerayı kareye tutun.
6. O uygulamada bağlantıyı açın. iPhone, VPN konfigürasyonu eklenip eklenmeyeceğini sorar. İzin verin.
7. Daha önce açılmayan siteyi açın.

<!-- screenshot: ../assets/screenshots/open/phone-qr.png | alt: Bilgisayar, telefon için anahtarı içeren bir QR kodu gösteriyor -->

## Hangi uygulamayı yüklemeli

- **Hiddify Proxy & VPN**, geliştirici Holistic Resilience. Ücretsiz, kodu tarar.
- **Happ - Proxy Utility**, geliştirici Flyfrog LLC. Ücretsiz, kodu tarar.
- **Streisand**, geliştirici ARCADIA ODYSSEY INC. Ücretsiz, kodu tarar.
- **Shadowrocket**, geliştirici Shadow Launch Technology Limited. $2.99, kodu tarar. Rusya App Store'unda da var.
- **Karing**, geliştirici Supernova Nebula LLC. Ücretsiz, anahtarı siz yapıştırırsınız. Rusya App Store'unda da var.

22 Aralık 2026'da ABD ve Rusya App Store'larında durum böyleydi. Fiyat ABD fiyatıdır.

> Bu kod, anahtarınızın kendisidir. Onu yabancılara göstermeyin ve fotoğrafını hiçbir yerde paylaşmayın. Bu uygulamaları başkaları yapıyor, bu proje onları denetlemiyor.

## İşe yaramadıysa

- **Kod yok.** Bilgisayar Karing için kod göstermez. Anahtarı kendinize, örneğin e-postayla gönderin ve iPhone'da kopyalayın. Karing'de ayarları açın, bir konfigürasyon ekleyin, anahtarı yapıştırın, geri dönün ve bağlanın.
- **Bilgisayarınız yok.** Anahtarı iPhone'da kopyalayın ve aynı şekilde bu uygulamalardan birine yapıştırın.
- **App Store'da bu uygulama yok.** Listeden başka birini alın.
- **Ücretsiz uygulama hemen para istiyor.** Büyük olasılıkla yanlış uygulama. Geliştiriciyi karşılaştırın.
- **“Bu uygulamanın desteklemediği anahtar.”** Başka bir uygulama veya başka bir anahtar seçin.
- **Telefon bağlanıyor ama siteler açılmıyor.** Başka bir anahtar deneyin. Yalnızca bankalar ve devlet hizmetleri açılıyorsa [Yalnızca izin verilen birkaç site açılıyor](allowed-sites-only.tr.md) sayfasını okuyun.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
