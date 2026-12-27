---
layout: guide
lang: tr
title: "Uygulamayı internet olmadan paylaşın"
description: "Uygulamayı ve sunucularınızı yakındaki birine Wi-Fi, kod veya USB bellekle verin."
entrance: open
order: 15
---

# Uygulamayı internet olmadan paylaşın

[English](without-internet.md)

Diğer kişi indirme sayfasını açamıyor. Uygulamayı ve çalışan sunucuları kendiniz verin.

> **Uygulamayı size biri mi veriyor?** Yalnızca tanıdığınız birinden alın. Yabancıdan gelen bir program cihazınızda her şeyi yapabilir.

**İhtiyacınız olan düğme: Uygulamayı paylaşın**

## Aynı odadasınız: Wi-Fi ile

1. Proxy Workbench'i açıp soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Tüm yöntemler ve ayarlar** düğmesine, ardından **Uygulamayı paylaşın** seçeneğine basın. **GitHub açılmıyor mu?** bölümünü açıp **İnternet olmadan ver** düğmesine basın.
3. **Uygulamayı şunun için ekle** alanında diğer cihazın sistemini seçin.
4. **Wi-Fi ile paylaş** düğmesine basın. Bir QR kodu ve sayı görürsünüz.
5. Diğer kişi aynı Wi-Fi ağına bağlanıp QR kodu kamerayla tarar ve sayfayı açar. Tarayıcı sertifika uyarısı gösterebilir; bu normaldir, sayfa sizin bilgisayarınızdadır. Ardından sayıyı yazar.
6. Uygulamayı o sayfadan indirip açar.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Diğer cihaz için gösterilen kod ve numara" width="440">

Android telefondan işlem daha kısadır: **Daha fazla**, ardından **Uygulamayı paylaşın**, **GitHub açılmıyor mu?** ve **Wi-Fi ile paylaş** seçeneklerine dokunun. Wi-Fi'nin internete bağlı olması gerekmez; telefonun erişim noktası yeterlidir.

## USB bellekle götürün

1. Diğer bilgisayar için uygulamayı [indirme sayfasından](https://proxyworkbench.com/download.tr.html) indirin. [Sağlama toplamını karşılaştırın](../program/download-warnings.md#step-2-compare-the-checksum) ve dosyayı belleğe kopyalayın.
2. Proxy Workbench'i açın, **İnternet** bölümünü, ardından **Tüm yöntemler ve ayarlar** ve **Uygulamayı paylaşın** seçeneklerini seçin. **GitHub açılmıyor mu?** bölümünü açın, **İnternet olmadan ver** düğmesine basın ve **Hangi sunucular verilsin** bölümünden sunucuları seçin.
3. **Dosya oluştur** düğmesine basın. Adı `.pwopen` ile biten bir dosya ve bir parola görürsünüz.
4. Dosyayı belleğe kopyalayın. Parolayı kâğıda yazıp ayrı yerde saklayın.
5. Diğer bilgisayarda iki dosyayı da bellekten kopyalayın ve [uygulamayı güvenle açın](../program/download-warnings.md#step-3-open-the-file).
6. Oradaki uygulamada aynı yeri açın: **Uygulamayı paylaşın → GitHub açılmıyor mu? → İnternet olmadan ver**. **Bana bir dosya verildi** düğmesine basın, `.pwopen` ile biten dosyayı seçin ve parolayı yazın.
7. **Dosyayı denetle**, ardından **Sunucuları ekle ve dosyaları kaydet** düğmesine basın. Sonra **Bağlan** düğmesine basın.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: Dosya kaydedildi ve uygulama parolasını gösteriyor -->

**Bilmeniz gereken bir şey var.** Sunucularınızı alan kişi onları sizin gibi kullanabilir. Yalnızca güvendiğiniz kişilere verin.

## İşe yaramadıysa

- **Kaydedilen dosyayı bulamıyorsunuz.** Dosya yolunun yanındaki **Kopyala** düğmesine basın. Mac'te Finder'da Cmd+Shift+G'ye basıp yapıştırın. Windows'ta bir klasörün adres çubuğuna yapıştırın, sondaki dosya adını silip Enter'a basın.
- **Diğer bilgisayar uygulamanın bir parçasının eksik olduğunu söylüyor.** Büyük olasılıkla antivirüs silmiştir: [ne yapmalı](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Ya da o sistem için uygulamayı dosyaya koyduysanız **Dosyadan al** seçeneğine basıp `.pwopen` dosyasını seçin.
- **Parola kabul edilmiyor.** Kâğıttakiyle harf gruplarını karşılaştırın. Parolada I, L, O veya U harfleri bulunmaz.
- **Tarayıcı sayfanın sertifikasıyla ilgili uyarı gösteriyor.** Bu normaldir; sayfa bilgisayarınızdadır. Numarayı karşılaştırın.
- **Diğer kişinin iPhone'u var.** [iPhone'u bağlama](phone-iphone.tr.md) sayfasına bakın.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
