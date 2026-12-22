---
layout: guide
lang: tr
title: "Android telefonda engellenen siteleri açın"
description: "Bir uygulama yükleyin ve tek bir düğmeye basın. Başlamak için bilgisayar, anahtar veya hesap gerekmez."
entrance: open
order: 5
---

# Android telefonda engellenen siteleri açın

[English](phone-android.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **3.3.3'ten yeni bir Workbench VPN gerekiyor.** 3.3.3 sürümü yalnızca kendi Trojan/TLS sunucunuzla çalışır ve onda böyle bir düğme yoktur. [Sürümler listesinde](https://github.com/DavidVoitenko/proxy-workbench/releases) daha yenisi yoksa bir sonrakini bekleyin.
<!-- {% endcomment %} -->

Telefon için ayrı bir uygulama var: Workbench VPN. Başlamak için bilgisayar, anahtar veya hesap gerekmez. Android 10 ve sonrası yüklü telefonlar içindir.

> **Uygulama yeni.** Henüz kimse onu gerçek telefonlarda denemedi, bu yüzden sizinkinde çalışmayabilir. İstediğiniz zaman silebilirsiniz.

**Size gereken düğme: Aç (Turn on)**

## Ne yapmalısınız

1. Telefonda [indirme sayfasını](https://davidvoitenko.github.io/proxy-workbench/download.html) açın ve Android dosyasına dokunun. Adı `.apk` ile biter. Dosyayı yalnızca oradan alın, asla bir sohbetten almayın.
2. İndirilen dosyayı açın. Android, tarayıcınızın uygulama yüklemesine izin verip vermediğinizi sorar. İzin verin ve **Yükle** düğmesine dokunun.
3. Bu izni geri alın: telefonun ayarlarında “bilinmeyen uygulamalar” diye arayın, tarayıcınızı seçin ve izni kapatın. Böylece hiçbir site size bu yolla uygulama sunamaz.
4. **Workbench VPN** uygulamasını açın, **Açık internet (Open internet)** bölümünü bulun ve **Aç (Turn on)** düğmesine dokunun.
5. Android, uygulamanın trafiğinizi izleyebileceği konusunda uyarır. Bunu her VPN için söyler. Kabul edin. Uygulamada **Engel aşma açık · sunucu yok (Bypass is on · no server)** yazar.
6. Daha önce açılmayan siteyi açın.

<!-- screenshot: ../assets/screenshots/open/android-on.png | alt: Telefondaki Workbench VPN şunu yazıyor: Engel aşma açık, sunucu yok (Bypass is on, no server) -->

Bu yol, sitenin adını filtreden gizler. IP adresiniz, yani bağlantınızın numarası aynı kalır. Bu yüzden bazı siteler için ayrıca anahtar gerekir.

## Bir site hâlâ açılmıyorsa anahtar ekleyin

1. Telefonda [anahtarı](i-have-a-key.tr.md) kopyalayın.
2. **Bağlantı veya abonelik ekle (Add links or a subscription)**, ardından **Panodan yapıştır (Paste from the clipboard)** ve **İleri (Next)** düğmesine dokunun. Uygulama ne bulduğunu gösterir. Anahtara “düğüm” (node) der.
3. **Düğümleri ekle (Add the nodes)**, ardından **Aç (Turn on)** düğmesine dokunun. Uygulamada **Bağlandı (Connected)** yazar.

## İşe yaramadıysa

- **Telefon dosya hakkında uyarıyor.** “Bilinmeyen geliştirici” uyarısı, mağaza dışından gelen bir uygulama için olağandır. Telefon bir virüs adı veriyorsa veya uygulamanın zararlı olduğunu söylüyorsa durun ve korumayı kapatmayın.
- **Dosya yüklenmiyor.** Ayarlarda **Telefon hakkında** bölümünde Android 10 veya sonrası yazıp yazmadığına bakın. Sürüm uygun mu? Mesajı not alın ve [bize sorun](it-does-not-work.tr.md).
- **Neyin engellendiğini görmek istiyorsunuz.** Uygulamada engel aşmayı kapatın, sonra **Engel aşmayı dene (Test the bypass)** düğmesine dokunun. Uygulama YouTube, Discord ve Instagram'ı dener.
- **Başka bir VPN açık.** Android yalnızca bir tanesine izin verir. Diğerini kapatın.
- **Banka uygulaması çalışmıyor.** Onu kullanırken **Kapat (Turn off)** düğmesine dokunun.
- **Yalnızca bankalar ve devlet hizmetleri açılıyor.** [Yalnızca izin verilen birkaç site açılıyor](allowed-sites-only.tr.md) sayfasını okuyun.
- **Uygulama tuhaf davranıyor.** Lütfen [ne olduğunu bize anlatın](it-does-not-work.tr.md). Bu, uygulamayı başkaları için de düzeltmemize yardım eder.
