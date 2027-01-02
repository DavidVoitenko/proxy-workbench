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

**Lazım olan düymə: Tətbiqi paylaş**


## `.pwpack` faylı və ehtiyat yeniləmə yerləri

4.8.0-dən sonrakı növbəti yeniləmədən başlayaraq layihə imzalanmış başlanğıcı (`one/head`) və server siyahısını (`one/fresh.txt`) `spare` budağında dərc edir. GitHub-a çıxışı olan hər kəs tam `.pwpack` faylını `python -m proxy_workbench.delivery.offline_pack make --output proxy-workbench.pwpack --allow-network` əmri ilə yığa bilər (kompüterdə **İnternet**, Android-də **Daha çox → Kömək → Mənə fayl verilib** bölməsində açılır).

**Ehtiyat yükləmə yerləri** aktiv olduqda və GitHub cavab vermədikdə tətbiq ayrıca yeniləmə imzası ilə yoxlanan versiyanı `raw.githubusercontent.com`, `cdn.jsdelivr.net` və öz HTTPS ünvanınızdan axtarır. Köhnə və ya geri çağırılmış versiyalar qəbul edilmir.

## Eyni otaqdasınız: Wi-Fi ilə

1. Proxy Workbench-i açın və soldan **İnternet** bölməsini seçin. Tətbiq hələ yoxdur? [Yükləyin](https://proxyworkbench.com/download.az.html) və [təhlükəsiz açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Bütün üsullar və ayarlar**, sonra **Tətbiqi paylaş** düyməsinə basın. **GitHub açılmır?** bölməsini açın və **İnternetsiz ötür** düyməsinə basın.
3. **Bunun üçün tətbiq əlavə et** altında digər cihazın sistemini seçin.
4. **Wi-Fi ilə paylaş** düyməsinə basın. QR kod və bir rəqəm görürsünüz.
5. Digər şəxs eyni Wi-Fi-yə qoşulur, kameranı QR koda tutur və səhifəni açır. Brauzer sertifikat barədə xəbərdarlıq edə bilər: bu normaldır, səhifə sizin kompüterinizdədir. Sonra həmin rəqəmi yazır.
6. Tətbiqi o səhifədən yükləyir və açır.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Digər cihaz üçün kod və rəqəm" width="440">

Android telefondan daha qısadır: **Daha çox**, sonra **Tətbiqi paylaş**, **GitHub açılmır?** və **Wi-Fi ilə paylaşın** seçin. Wi-Fi-də internet lazım deyil, telefonun giriş nöqtəsi kifayətdir.

## Fleş kartla aparırsınız

1. Digər kompüter üçün tətbiqi [yükləmə səhifəsindən](https://proxyworkbench.com/download.az.html) endirin. [Yoxlama məbləğini müqayisə edin](../program/download-warnings.md#step-2-compare-the-checksum) və faylı fleş karta köçürün.
2. Proxy Workbench-i açın, **İnternet**, sonra **Bütün üsullar və ayarlar** və **Tətbiqi paylaş** seçin. **GitHub açılmır?** bölməsini açın, **İnternetsiz ötür** düyməsinə basın və **Hansı serverlər verilsin** altında serverləri seçin.
3. **Fayl yarat** düyməsinə basın. Sonu `.pwopen` ilə bitən fayl və parol görünür.
4. Həmin faylı fleş karta köçürün. Parolu kağıza yazın və ayrı saxlayın.
5. Digər kompüterdə hər iki faylı fleş kartdan köçürün və [tətbiqi təhlükəsiz açın](../program/download-warnings.md#step-3-open-the-file).
6. Oradakı tətbiqdə eyni yeri açın: **Tətbiqi paylaş** → **GitHub açılmır?** → **İnternetsiz ötür**. **Mənə fayl verdilər** düyməsinə basın, sonu `.pwopen` ilə bitən faylı seçin və parolu yazın.
7. **Faylı yoxla**, sonra **Serverləri əlavə et və faylları saxla** düyməsinə basın. İndi **Qoşul** düyməsinə basın.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: Fayl saxlanılıb və tətbiq onun parolunu göstərir -->

**Bilməli olduğunuz bir məqam.** Serverlərinizi alan şəxs onlardan sizin kimi istifadə edir. Onları yalnız etibar etdiyiniz insanlara verin.

## İşləmirsə

- **Saxlanılan faylı tapa bilmirsiniz.** Yolun yanındakı **Kopyala** düyməsinə basın. Mac-da Finder-də Cmd+Shift+G basın və yapışdırın. Windows-da qovluğun ünvan sətrinə yapışdırın, sondakı fayl adını silin və Enter basın.
- **Digər kompüter tətbiqin bir hissəsinin çatışmadığını deyir.** Böyük ehtimalla antivirus onu silib: [nə etməli](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Yaxud **Fayldan götür** düyməsinə basın və əgər bu sistem üçün tətbiqi ora qoymusunuzsa, `.pwopen` faylını seçin.
- **Parol uyğun gəlmir.** Onu kağızla qrup-qrup müqayisə edin. Orada heç vaxt I, L, O və ya U hərfləri olmur.
- **Brauzer səhifənin sertifikatı barədə xəbərdarlıq edir.** Bu normaldır: səhifə sizin kompüterinizdədir. Rəqəmi müqayisə edin.
- **Digər şəxsin iPhone-u var.** Bax: [iPhone qoşun](phone-iphone.az.md).

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
