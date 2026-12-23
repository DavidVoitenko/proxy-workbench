---
layout: guide
lang: tr
title: "Uygulamayı ve anahtarları internetsiz verin"
description: "Uygulamayı ve anahtarlarınızı USB bellekle başka bir bilgisayara taşıyın."
entrance: open
order: 11
---

# Uygulamayı ve anahtarları internetsiz verin

[English](without-internet.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **3.3.3'ten yeni bir sürüm gerekiyor.** Sürüm numarası, uygulama sayfasının en altında yazar. [Sürümler listesinde](https://github.com/DavidVoitenko/proxy-workbench/releases) daha yenisi yoksa bu düğmeler uygulamaya henüz gelmemiş demektir.
<!-- {% endcomment %} -->

Karşınızdaki kişi indirme sayfasını veya içinde anahtar olan bir mesajı açamıyor. İkisini de USB bellekle götürün. Anahtarlar parolalı bir dosyada taşınır.

> **Size biri USB bellek mi getirdi?** Yalnızca tanıdığınız birinden alın. Yabancı birinin belleğindeki program bilgisayarınızda her şeyi yapabilir. Belleği getiren kişi uygulamayı önceden kontrol etmelidir, 1. adıma bakın.

**Size gereken düğme: Dosya oluştur**

## Sizin bilgisayarınızda

1. Diğer bilgisayar için uygulamayı [indirme sayfasından](https://davidvoitenko.github.io/proxy-workbench/download.html) indirin: Windows veya Mac. [Sağlama değerini (checksum) karşılaştırın](../download-warnings.md#step-2-compare-the-checksum) ve dosyayı belleğe kopyalayın.
2. Proxy Workbench'te **Açık internet** bölümünü, ardından **Telefon ve diğer kişiler** ve **Uygulamayı ve anahtarları internetsiz verin** başlıklarını seçin.
3. **Hangi anahtarlar verilsin** alanında bir anahtar veya çalışanların hepsini seçin.
4. **Dosya oluştur** düğmesine tıklayın. Adı `.pwopen` ile biten dosyanın yerini ve bir parola görürsünüz.
5. Bu dosyayı belleğe kopyalayın. Parolayı kâğıda yazın ve bellekten ayrı bir yerde tutun.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: Anahtarların bulunduğu dosya kaydedildi, uygulama parolasını gösteriyor -->

## Diğer bilgisayarda

1. Uygulamayı bellekten kopyalayın ve [güvenle açın](../download-warnings.md#step-3-open-the-file). `.pwopen` dosyasını da kopyalayın.
2. Uygulamada aynı yere gidin ve **Bana bir dosya verildi** başlığına tıklayın.
3. **Size verilen dosya (.pwopen)** alanına tıklayın ve dosyayı seçin.
4. Parolayı yazın. **Dosyayı denetle**, ardından **Anahtarları ekle ve dosyaları kaydet** düğmesine tıklayın.
5. **Bağlan** düğmesine tıklayın.

İlk bağlantıda yine de GitHub'dan yaklaşık 20 MB indirilir, bu yüzden o bilgisayara bir kez açık bir ağ gerekir.

## İşe yaramadıysa

- **Kaydedilen dosyayı bulamıyorsunuz.** Klasörü gizli olabilir. Yolun yanındaki **Kopyala** düğmesine tıklayın. Mac'te Finder'dayken Cmd+Shift+G tuşlarına basıp yapıştırın. Windows'ta yolu bir klasörün adres çubuğuna yapıştırın, sondaki dosya adını silin ve Enter'a basın.
- **“Bağlantı bileşeni indirilemedi.”** Orada GitHub engelli. O bilgisayarı bir kez başka bir ağa bağlayın, örneğin bir arkadaşınızın evinde.
- **Parola kabul edilmiyor.** Kâğıttakiyle grup grup karşılaştırın. İçinde I, L, O ve U harfleri hiçbir zaman bulunmaz.
- **İki cihaz da aynı odada.** **Wi-Fi ile paylaş** düğmesi aynı işi bellek olmadan yapar.
- **Karşınızdaki kişinin telefonu var.** Android dosyasını telefona kabloyla kopyalayın. [Anahtarsız çalışır](phone-android.tr.md). iPhone için anahtar, [ekranınızdaki bir koda](phone-iphone.tr.md) sığar.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
