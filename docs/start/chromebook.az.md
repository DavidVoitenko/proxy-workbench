---
layout: guide
lang: az
title: "Chromebook-da VPN: proxy və ya Android tətbiqi"
description: "Chromebook-u telefon və ya kompüter proxy-si ilə qoşun, ya da idarə olunmayan cihazda Linux və ADB ilə Workbench VPN quraşdırın."
entrance: open
order: 3.6
---

# Chromebook-da VPN: proxy və ya Android tətbiqi

[English](chromebook.md)

Chromebook-da VPN istəyirsiniz, amma ChromeOS `.apk` fayllarını Android telefon kimi sadəcə toxunmaqla quraşdırmır.

## Ən sadə yol: telefon və ya kompüterdən proxy

Linux və ya tərtibatçı ayarları lazım deyil ([ChromeOS Wi-Fi ayarları](https://support.google.com/chromebook/answer/1047420)):

1. Eyni Wi-Fi şəbəkəsində (qonaq şəbəkəsində deyil) [Android telefondan](share-from-phone.az.md) və ya [kompüterdən](tv-console-router.az.md) paylaşımı başladın.
2. Chromebook-da sağ altdakı saata klikləyin → Settings → Network → Wi-Fi → şəbəkənizin adı.
3. Proxy bölməsini açın, Manual proxy configuration seçin və Use the same proxy for all protocols seçimini yandırın (təklif olunarsa, `/proxy.pac` keçidini də yapışdıra bilərsiniz).
4. Android telefonda və ya kompüterdə göstərilən **Ünvan** və **Port** məlumatlarını daxil edin, istifadəçi adı və parolu boş buraxın.
5. Sayt açın və Android telefonda və ya kompüterdə **Bəli, icazə verin** düyməsinə toxunun.

İşi bitirəndə Proxy seçimini Direct internet connection vəziyyətinə qaytarın, yoxsa Chromebook-da internet kəsiləcək. Yalnız proxy istifadə edən tətbiqlər trafiki onun üzərindən göndərir.

## Android tətbiqini Linux və ADB ilə quraşdırın

[Android tətbiqlərini](https://support.google.com/chromebook/answer/7021273) və [Linux-u](https://support.google.com/chromebook/answer/9145439) dəstəkləyən şəxsi (idarə olunmayan) Chromebook-da Workbench VPN-i [ADB sazlaması](https://chromeos.dev/en/android-environment/deploying-apps) ilə quraşdıra bilərsiniz:

ADB-ni yandırmazdan əvvəl yerli fayllarınızın ehtiyat nüsxəsini çıxarın. Sonradan onu söndürmək üçün zavod ayarlarına qaytarmaq (Powerwash) lazım gələ bilər.

1. Settings → Developers → Linux development environment bölməsini açın və Turn on seçin.
2. Linux development environment altında Develop Android apps bölməsini açın və ADB debugging seçimini yandırın. Chromebook yenidən başlayır.
3. [Yükləmə səhifəsindən](https://proxyworkbench.com/download.az.html#android) `.apk` faylını yükləyin: Intel/AMD Chromebook-lar üçün `x86-64`, ARM Chromebook-lar üçün `ARM64` götürün. Onu Linux files qovluğunda saxlayın.
4. Linux terminalında lazımdırsa `adb` paketini quraşdırın. `adb connect arc` əmrini işə salın, sorğunu təsdiqləyin və `adb install filename.apk` əmrini icra edin.
5. Başladıcıdan Workbench VPN-i açın, **Başla** və **Qoşulun** düymələrinə toxunun.

Məktəb və ya iş Chromebook-ları çox vaxt həm proxy dəyişikliklərini, həm də ADB-ni bloklayır.

## İşləmirsə

- ADB seçimi yoxdur və ya aktiv deyil. İdarə olunan məktəb və ya iş Chromebook-ları yerli ADB-ni söndürür; icazə varsa proxy yolundan və ya [öz serveriniz olan yönləndiricidən](home-router.az.md) istifadə edin.
- Tətbiq quraşdırılmır. Faylın prosessora uyğun olduğundan əmin olun (`x86-64` və ya `ARM64`).
- Məxfilik qeydi. Tanımadığınız şəxslərin pulsuz serverləri üzərindən parol daxil etməyin və bank əməliyyatı aparmayın ([Təhlükəsizdirmi?](is-it-safe.az.md)).

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
