---
layout: guide
lang: tr
title: "Fire TV Stick: VPN uygulamamızı yükleyin"
description: "Fire OS 7 veya daha yeni Fire TV’ye Workbench VPN yükleyin, kumandayla kullanın ve kaldırın."
entrance: open
order: 20.6
---

# Fire TV Stick: VPN uygulamamızı yükleyin

[English](fire-tv.md)

**İhtiyacınız olan düğme: Bağlan**

## Fire TV’me uyar mı

Settings → My Fire TV (veya Device & Software) → About bölümünü açıp sistem sürümünü bulun.

- **Fire OS 7 veya daha yeni:** uygulama yüklenebilir. [Amazon listesine](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) göre bunlara Fire TV Stick 4K (2023), 4K Max (2023) ve 4K Plus (2025) dahildir. 3. nesil Stick, Stick Lite ve ilk 4K Max da uygundur.
- **Fire OS 6 veya daha eski:** yüklenmez, çünkü uygulamamız Android 8 gerektirir ve [Fire OS 6, Android 7.1’dir](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html).
- **Vega OS:** Android dosyamız buraya yüklenmez. Örneğin 4K Select ve 2026 stick modelleri böyledir, [listeye bakın](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html).

Uymuyorsa bilgisayardan bir HDMI kablosu veya [kendi sunucunuzla bir yönlendirici](tv-console-router.tr.md#deneyimli-kullanıcılar-için-yönlendirici) kullanın.

## Android uygulamamızı yükleyin

1. Settings → My Fire TV → About bölümünü açın, cihaz adını seçin ve orta düğmeye 7 kez basın. Developer Options görünür.
2. Amazon Appstore’da, web adresinden dosya indiren Downloader gibi bir uygulama bulup yükleyin.
3. Developer Options içinde o uygulama için [bilinmeyen kaynaklardan uygulamalara izin verin](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (Install unknown apps).
4. Bu uygulamada [indirme sayfasını](https://proxyworkbench.com/download.tr.html) açın ve `android-armv7.apk` dosyasını indirin ([hangi dosya](../phone/personal-vpn-android.md#which-file-to-take)). Fire TV kabul etmezse `android-arm64.apk` dosyasını indirin.
5. Yükleyin, **Workbench VPN** uygulamasını açın ve 3. adımdaki izni yeniden kapatın.
6. **Bağlan** düğmesine basın, **Anladım, bağlan** (yabancıların sunucuları dahil) veya **Yabancıların sunucuları olmadan** seçeneğini seçin ve VPN isteğini onaylayın.

Yabancıların sunucuları üzerinden parola girmeyin ve bankacılık sitelerini veya uygulamalarını açmayın.

## Android uygulamamızda kumanda

- Ok tuşları parlak çerçeveyi hareket ettirir, orta düğme seçim yapar, Geri önceki sayfaya döner.
- **Ana sayfa**, **Ülkeler** ve **Daha fazla** seçeneklerine ulaşmak için son satırın aşağısına basın.
- TV’de kamera yoktur: kendi sunucunuzun QR kodu burada taranamaz.
- Uygulama Android’in izin penceresini göstermediğini söylerse VPN başlatılamaz. Kalıcı olarak ayarlanmış başka bir VPN’i kapatın; işe yaramazsa kabloyu veya yönlendiriciyi kullanın.

## Uygulamayı kaldırın

**Bağlantıyı kes** düğmesine basın, ardından Fire TV’de Settings → Applications → Manage Installed Applications → Workbench VPN → [Uninstall](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48) yolunu izleyin.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
