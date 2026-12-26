---
layout: guide
lang: az
title: "Sertifikat xətası: müdaxilə, yoxsa adi şəbəkə?"
description: "Brauzer sertifikat haqqında xəbərdarlıq edəndə nəyi yoxlamalı ki, saxtalaşdırmanı saat, Wi-Fi və ya iş şəbəkəsi problemindən ayırasınız."
entrance: both
order: 2.5
---

# Sertifikat xətası: müdaxilə, yoxsa adi şəbəkə?

[English](certificate-error.md)

Brauzer sayt sertifikatı haqqında xəbərdarlıq edir və ya bağlantının məxfi olmadığını yazır və davam etməyin təhlükəsiz olub-olmadığını bilmək istəyirsiniz.

1. Dayanın və xəbərdarlıqdan keçməyin. Sertifikat xəbərdarlığı olan səhifədə heç vaxt parol, kart məlumatı və ya kod daxil etməyin.
2. Cihazın tarix və vaxtını yoxlayın. Səhv saat və ya saat qurşağı etibarlı sertifikatları vaxtı bitmiş və ya hələ qüvvəyə minməmiş kimi göstərir ([Chrome köməyi](https://support.google.com/chrome/answer/6098869), [Firefox köməyi](https://support.mozilla.org/kb/troubleshoot-security-error-codes-secure-websites)). Avtomatik vaxtı seçin və səhifəni yeniləyin.
3. İctimai Wi-Fi və tanımadığınız şəxslərin serverlərini yoxlayın. Otel və ya kafedə əvvəlcə şəbəkəyə giriş səhifəsini tamamlayın. Pulsuz server və ya proxy aktivdirsə, bağlantını kəsin və ya serveri dəyişin. [Sertifikat yoxlamaları](../vpn/certificate-errors.md) və tətbiqin açıq serverlərlə necə işlədiyi haqqında oxuyun ([Tanımadığınız şəxslərin serverlərindən qorunma](../vpn/strangers-servers.md)).
4. İş şəbəkəsini və ya antivirusun HTTPS skanerini yoxlayın. Sertifikatı verən qurumu görmək üçün xəbərdarlıq təfərrüatlarını açın və İT administratorunuzdan soruşun. Proxy Workbench-də öz daxili HTTPS xidmətinizi yoxlamaq üçün yalnız administratorun SHA-256 ilə təsdiqlənmiş kök sertifikatını həmin tək sayt üçün təsdiqləyin ([Bir xidmət üçün korporativ CA](../gateway/personal-ca.md), [Korporativ CA](../gateway/corporate-ca.md)).
5. Oflayn Wi-Fi ötürməsi zamanı bir yerli xəbərdarlıq gözləyin. Tətbiqi [Tətbiqi internetsiz ötürün](without-internet.az.md) yolu ilə qəbul edəndə brauzer xəbərdarlıq edir, çünki səhifə digər şəxsin cihazından verilir. Yalnız etibar etdiyiniz şəxsin göstərdiyi QR koddan istifadə edin. Rəqəmi daxil etməzdən əvvəl onların ekranındakı ünvanı yoxlayın.
6. Problemin müxtəlif şəbəkələrdə yalnız bir saytda olub-olmadığını yoxlayın. Digər HTTPS saytları normal açılırsa, sayt sahibinin sertifikatının vaxtı bitmiş və ya səhv qurulmuş ola bilər.

## İşləmirsə və ya artıq davam etmisinizsə

Tanımadığınız şəxslərin serverlərindən ayrılın və adi bağlantınıza və ya [öz serverinizə](own-server.az.md) keçin. Xəbərdarlıqdan sonra parol və ya kart nömrəsi daxil etmisinizsə, [Bu nə qədər təhlükəsizdir?](is-it-safe.az.md) səhifəsindəki bərpa addımlarını yerinə yetirin.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən layihəyə yazın.
