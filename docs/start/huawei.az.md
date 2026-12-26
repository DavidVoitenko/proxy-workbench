---
layout: guide
lang: az
title: "Huawei telefon və ya planşetdə VPN"
description: "Workbench VPN quraşdırmaq və ya proxy istifadə etmək üçün Huawei cihazınızın EMUI/HarmonyOS 2-4 və ya HarmonyOS NEXT (5+) işlətdiyini yoxlayın."
entrance: open
order: 2.3
---

# Huawei telefon və ya planşetdə VPN

[English](huawei.md)

Huawei cihazında Workbench VPN istəyirsiniz, amma `.apk` faylının quraşdırılıb-quraşdırılmayacağı və ya kompüter proxy-sinin lazım olub-olmadığı aydın deyil.

## Android uyğunluğunu yoxlayın

Ayarlar → Telefon haqqında bölməsini yoxlayın ([Huawei Dəstəyi](https://consumer.huawei.com/en/support/) və [Huawei Developers](https://developer.huawei.com/consumer/en/)):

| Sistem versiyası | Workbench VPN işlədə bilər? | Nə etməli |
| --- | --- | --- |
| EMUI 10-dan 14-dək | Cihaz Android 10 və ya daha yeni versiyanı dəstəkləyirsə | Workbench VPN-i aşağıdakı kimi birbaşa quraşdırın |
| Android tətbiq dəstəkli HarmonyOS 2-dən 4-dək | Cihaz Android 10 və ya daha yeni versiyanı dəstəkləyirsə | Workbench VPN-i aşağıdakı kimi birbaşa quraşdırın |
| EMUI 9 və ya daha köhnə (Android 9 və ya daha köhnə) | Xeyr | [Kompüterdən](tv-console-router.az.md#old-phone) və ya [başqa telefondan](share-from-phone.az.md) Wi-Fi proxy istifadə edin |
| HarmonyOS NEXT / HarmonyOS 5+ | Xeyr | Android `.apk` fayllarını işlətmir; [kompüterdən](tv-console-router.az.md), [başqa telefondan](share-from-phone.az.md) və ya [yönləndiricidən](home-router.az.md) proxy istifadə edin |

## EMUI 10+ və ya HarmonyOS 2-4 (Android) cihazda quraşdırma

1. [Yükləmə səhifəsini](https://proxyworkbench.com/download.az.html#android) açın və `ARM64` `.apk` faylını yükləyin.
2. Ayarlar → Təhlükəsizlik (və ya Təhlükəsizlik və məxfilik) → Daha çox ayar → Xarici mənbələrdən tətbiq quraşdır bölməsini açın və brauzerinizə icazə verin.
3. Yüklənmiş `.apk` faylını açın. HarmonyOS App Guard tətbiqin AppGallery-dən olmadığı barədə xəbərdarlıq edirsə, yalnız onu rəsmi səhifəmizdən yükləmiş və SHA-256-nı yoxlamısınızsa davam edin.
4. Workbench VPN-i açın, **Başla**, sonra **Qoşulun** düyməsinə toxunun və VPN sorğusu ilə razılaşın.
5. 2-ci addımdakı xarici mənbə icazəsini söndürün. İstəsəniz, Ayarlar → Batareya → Tətbiq işə salma bölməsini açın, Workbench VPN-i tapın, Avtomatik idarə et seçimini söndürün və telefonun VPN-i bağlamaması üçün Arxa planda işlət seçimini aktiv saxlayın.

Pulsuz serverlər tanımadığınız şəxslərə məxsusdur və onlar hansı saytları açdığınızı görə bilərlər. Onlarda bank işləri və şifrələrdən çəkinin ([Bu nə qədər təhlükəsizdir?](is-it-safe.az.md)).

## İşləmədisə

- Fayl açılmır və ya uyğun deyil deyir. Cihazınız HarmonyOS NEXT (5+) və ya EMUI 9 və daha köhnə versiya işlədə bilər. [Kompüterdən](tv-console-router.az.md) və ya [Android telefondan](share-from-phone.az.md) Wi-Fi proxy, ya da [öz serverinizlə yönləndirici](home-router.az.md) istifadə edin.
- Sistem zərərli proqram və ya virus bildirir. Dərhal dayanın və xəbərdarlığı keçməyin; yükləmə səhifəsində faylın SHA-256 dəyərini yoxlayın.
- Ekran söndükdə VPN kəsilir. 5-ci addımdakı Tətbiq işə salma batareya ayarını yoxlayın.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-da layihəyə yazın.
