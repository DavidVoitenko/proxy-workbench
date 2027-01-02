---
layout: guide
lang: tr
title: "Huawei telefon veya tablette VPN"
description: "Workbench VPN yüklemek veya proxy kullanmak için Huawei cihazınızın EMUI/HarmonyOS 2 ila 4 mü yoksa HarmonyOS NEXT (5+) mi çalıştırdığını denetleyin."
entrance: open
order: 2.3
---

# Huawei telefon veya tablette VPN

[English](huawei.md)

Bir Huawei cihazda Workbench VPN kullanmak istiyorsunuz, ama `.apk` dosyasının yüklenip yüklenmeyeceği ya da bilgisayar proxy'si gerekip gerekmediği net değil.

## Android uyumluluğunu denetleyin

Ayarlar → Telefon hakkında bölümünü denetleyin ([Huawei Destek](https://consumer.huawei.com/en/support/) ve [Huawei Developers](https://developer.huawei.com/consumer/en/) sayfalarına bakın):

| Sistem sürümü | Workbench VPN çalışır mı? | Ne yapmalı |
| --- | --- | --- |
| EMUI 8 ila 14 | Cihaz Android 8 veya üzerini destekliyorsa | Workbench VPN'i doğrudan aşağıdan yükleyin |
| Android uygulama destekli HarmonyOS 2 ila 4 | Cihaz Android 8 veya üzerini destekliyorsa | Workbench VPN'i doğrudan aşağıdan yükleyin |
| EMUI 5 veya daha eski (Android 7 veya daha eski) | Hayır | Bir [bilgisayardan](tv-console-router.tr.md#old-phone) veya [başka bir telefondan](share-from-phone.tr.md) Wi-Fi proxy kullanın |
| HarmonyOS NEXT / HarmonyOS 5+ | Hayır | Android `.apk` dosyalarını çalıştırmaz; bir [bilgisayardan](tv-console-router.tr.md), [başka bir telefondan](share-from-phone.tr.md) veya [yönlendiriciden](home-router.tr.md) proxy kullanın |

## EMUI 8+ veya HarmonyOS 2 ila 4 (Android) üzerinde kurulum

1. [İndirme sayfasını](https://proxyworkbench.com/download.tr.html#android) açın ve `ARM64` `.apk` dosyasını indirin.
2. Ayarlar → Güvenlik (veya Güvenlik ve gizlilik) → Diğer ayarlar → Harici kaynaklardan uygulama yükle bölümünü açın ve tarayıcınıza izin verin.
3. İndirilen `.apk` dosyasını açın. HarmonyOS App Guard uygulamanın AppGallery'den olmadığını söylerse, yalnızca resmi sayfamızdan indirip SHA-256 değerini denetlediyseniz devam edin.
4. Workbench VPN'i açın, **Başla**, ardından **Bağlan** düğmesine dokunun ve VPN istemini onaylayın.
5. 2. adımdaki harici kaynak iznini kapatın. İsteğe bağlı olarak Ayarlar → Pil → Uygulama başlatma bölümünü açın, Workbench VPN'i bulun, Otomatik yönet seçeneğini kapatın ve telefonun VPN'i kapatmaması için Arka planda çalış seçeneğini açık bırakın.

Ücretsiz sunucular yabancılara aittir ve hangi siteleri ziyaret ettiğinizi görebilirler. Bu sunucularda bankacılık işlemi yapmayın ve parola girmeyin ([Ne kadar güvenli?](is-it-safe.tr.md)).

## İşe yaramadıysa

- Dosya açılmıyor veya uyumsuz diyor. Cihazınız HarmonyOS NEXT (5+) ya da EMUI 5 veya daha eski bir sürüm çalıştırıyor olabilir. Bir [bilgisayardan](tv-console-router.tr.md) veya [Android telefondan](share-from-phone.tr.md) Wi-Fi proxy ya da [kendi sunucunuzla bir yönlendirici](home-router.tr.md) kullanın.
- Sistem kötü amaçlı yazılım veya virüs bildiriyor. Hemen durun ve uyarıyı atlamayın; indirme sayfasında dosyanın SHA-256 değerini doğrulayın.
- Ekran kapanınca VPN kesiliyor. 5. adımdaki Uygulama başlatma pil ayarını denetleyin.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
