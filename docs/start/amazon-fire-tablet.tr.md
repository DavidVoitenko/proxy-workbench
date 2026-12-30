---
layout: guide
lang: tr
title: "Amazon Fire tablette VPN"
description: "Fire tabletinizde Fire OS 7 mi yoksa daha eski bir sürüm mü çalıştığını kontrol edin, ardından Workbench VPN kurun veya Wi-Fi proxy kullanın."
entrance: open
order: 3.7
---

# Amazon Fire tablette VPN

[English](amazon-fire-tablet.md)

Amazon Fire tabletlerde Google Play bulunmaz ve eski Fire OS sürümleri Workbench VPN (Android uygulaması) için fazla eskidir.

## Fire OS sürümünüzü kontrol edin

Fire OS sürümünüzü görmek için **Settings → Device Options → System Updates** bölümünü açın ([Amazon’un tablet model listesine](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices) bakın):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (Android 11, API 30 tabanlı) Android sürüm şartını karşılar. Fire 7 (12. nesil, 2022), Fire HD 8 (12. nesil, 2022 ve 2024), Fire HD 10 (13. nesil, 2023) ve Fire Max 11 (13. nesil, 2023) bunlara örnektir.
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (Android 9 tabanlı) da uygundur.
- Fire OS 6 (Android 7.1 tabanlı) veya daha eski sürümler: Workbench VPN Android 8 veya üzerini gerektirir ve kurulmaz. Bir [telefondan](share-from-phone.tr.md) veya [bilgisayardan](tv-console-router.tr.md) Wi-Fi proxy ya da bir [yönlendirici](home-router.tr.md) kullanın.

## Android uygulamasını Fire OS 7’ye kurun

1. Tablette Silk Browser’ı açın, [indirme sayfasına](https://proxyworkbench.com/download.tr.html#android) gidin ve `ARM64` `.apk` dosyasını indirin. Kurulmazsa `ARMv7` dosyasını deneyin.
2. **Settings → Security & Privacy → Apps from Unknown Sources** (veya Install unknown apps) bölümünü açın.
3. Silk Browser’ın (veya `.apk` dosyasını açacağınız Dosyalar uygulamasının) uygulama kurmasına izin verin.
4. İndirdiğiniz `.apk` dosyasını açın ve **Yükle** seçeneğine dokunun.
5. 2. adımdaki ayara geri dönüp bu izni yeniden kapatın.
6. Workbench VPN’i açın, önce **Başla**, sonra **Bağlan** seçeneğine dokunun ve VPN istemini onaylayın.

Ücretsiz sunucular tanımadığınız kişilere aittir; bu kişiler hangi sitelere girdiğinizi görebilir. Bu sunucularda bankacılık işlemleri yapmayın ve parola girmeyin ([Ne kadar güvenli?](is-it-safe.tr.md)).

## İşe yaramadıysa

- **“There was a problem parsing the package.”** Çoğu zaman tablet Fire OS 6 veya daha eski bir sürümde (Android 7.1 veya altı) çalışıyordur ya da indirme yarım kalmıştır. Dosyayı silin ve önce Fire OS sürümünüzü kontrol edin.
- Yanlış mimari hatası. Aynı indirme sayfasından `ARMv7` `.apk` dosyasını deneyin.
- Bilinmeyen geliştirici uyarısı. Amazon Appstore dışında bu normaldir. Uyarıda kötü amaçlı yazılım veya virüs yazıyorsa durun ve güvenlik kontrollerini kapatmayın.
- Başka bir seçenek gerekiyor. VPN’i bir [bilgisayardan](tv-console-router.tr.md) veya [Android telefondan](share-from-phone.tr.md) Wi-Fi proxy üzerinden paylaşın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
