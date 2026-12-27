---
layout: guide
lang: az
title: "Tətbiqi internetsiz paylaşın"
description: "Tətbiqi və serverlərinizi yaxınınızdakı birinə verin: Wi-Fi ilə, kodlarla və ya fleş kartla."
entrance: open
order: 15
---

# Tətbiqi internetsiz paylaşın

[English](without-internet.md)

Digər insan yükləmə səhifəsini aça bilmir. Tətbiqi və işlək serverləri ona özünüz verin.

> **Tətbiqi sizə kimsə verir?** Onu yalnız tanıdığınız şəxsdən götürün. Tanımadığınız birinin proqramı cihazınızda istədiyi hər şeyi edə bilər.

**Lazım olan düymə: Share the app (Tətbiqi paylaş)**

## Eyni otaqdasınız: Wi-Fi ilə

1. Proxy Workbench-i açın və soldan **Internet** (İnternet) bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (Bütün üsullar və ayarlar), sonra **Share the app** (Tətbiqi paylaş) düyməsinə basın. **GitHub does not open?** (GitHub açılmır?) bölməsini açın və **Give it without internet** (İnternetsiz ver) düyməsinə basın.
3. **Add the app for** (Tətbiqi əlavə et) altında digər cihazın sistemini seçin.
4. **Share over Wi-Fi** (Wi-Fi ilə paylaşın) düyməsinə basın. QR kod və bir rəqəm görürsünüz.
5. Digər şəxs eyni Wi-Fi-yə qoşulur, kameranı QR koda tutur və səhifəni açır. Brauzer sertifikat barədə xəbərdarlıq edə bilər: bu normaldır, səhifə sizin kompüterinizdədir. Sonra həmin rəqəmi yazır.
6. Tətbiqi o səhifədən yükləyir və açır.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Digər cihaz üçün kod və rəqəm" width="440">

Android telefondan daha qısadır: **Daha çox**, sonra **Tətbiqi paylaş**, **GitHub açılmır?** və **Wi-Fi ilə paylaşın** seçin. Wi-Fi-də internet lazım deyil, telefonun giriş nöqtəsi kifayətdir.

## Fleş kartla aparırsınız

1. Digər kompüter üçün tətbiqi [yükləmə səhifəsindən](https://proxyworkbench.com/download.az.html) endirin. [Yoxlama məbləğini müqayisə edin](../program/download-warnings.md#step-2-compare-the-checksum) və faylı fleş karta köçürün.
2. Proxy Workbench-i açın, **Internet** (İnternet), sonra **All ways and settings** (Bütün üsullar və ayarlar) və **Share the app** (Tətbiqi paylaş) seçin. **GitHub does not open?** (GitHub açılmır?) bölməsini açın, **Give it without internet** (İnternetsiz ver) düyməsinə basın və **Which servers to give** (Hansı serverlər verilsin) altında serverləri seçin.
3. **Make a file** (Fayl yarat) düyməsinə basın. Sonu `.pwopen` ilə bitən fayl və parol görünür.
4. Həmin faylı fleş karta köçürün. Parolu kağıza yazın və ayrı saxlayın.
5. Digər kompüterdə hər iki faylı fleş kartdan köçürün və [tətbiqi təhlükəsiz açın](../program/download-warnings.md#step-3-open-the-file).
6. Oradakı tətbiqdə eyni yeri açın: **Share the app → GitHub does not open? → Give it without internet** (Tətbiqi paylaş → GitHub açılmır? → İnternetsiz ver). **I was given a file** (Mənə fayl verildi) düyməsinə basın, sonu `.pwopen` ilə bitən faylı seçin və parolu yazın.
7. **Check the file** (Faylı yoxla), sonra **Add the servers and save the files** (Serverləri əlavə et və faylları saxla) düyməsinə basın. İndi **Connect** (Qoşulun) düyməsinə basın.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: Fayl saxlanılıb və tətbiq onun parolunu göstərir -->

**Bilməli olduğunuz bir məqam.** Serverlərinizi alan şəxs onlardan sizin kimi istifadə edir. Onları yalnız etibar etdiyiniz insanlara verin.

## İşləmirsə

- **Saxlanılan faylı tapa bilmirsiniz.** Yolun yanındakı **Copy** (Kopyala) düyməsinə basın. Mac-da Finder-də Cmd+Shift+G basın və yapışdırın. Windows-da qovluğun ünvan sətrinə yapışdırın, sondakı fayl adını silin və Enter basın.
- **Digər kompüter tətbiqin bir hissəsinin çatışmadığını deyir.** Böyük ehtimalla antivirus onu silib: [nə etməli](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Yaxud **Take it from a file** (Fayldan götür) düyməsinə basın və əgər bu sistem üçün tətbiqi ora qoymusunuzsa, `.pwopen` faylını seçin.
- **Parol uyğun gəlmir.** Onu kağızla qrup-qrup müqayisə edin. Orada heç vaxt I, L, O və ya U hərfləri olmur.
- **Brauzer səhifənin sertifikatı barədə xəbərdarlıq edir.** Bu normaldır: səhifə sizin kompüterinizdədir. Rəqəmi müqayisə edin.
- **Digər şəxsin iPhone-u var.** Bax: [iPhone qoşun](phone-iphone.az.md).

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
