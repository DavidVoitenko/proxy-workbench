---
layout: guide
lang: tr
title: "Akıllı TV ve TV kutusu için ücretsiz VPN"
description: "Workbench VPN'i Android TV, Google TV ve Fire TV'ye (Fire OS 7+) doğrudan kurun; Samsung, LG ve Apple TV seçeneklerini görün."
entrance: open
order: 65
---

# Akıllı TV ve TV kutusu için ücretsiz VPN

[English](free-vpn-tv.md)

Android TV, Google TV (Android 8+) ve Fire TV’de (Fire OS 7+) **Workbench VPN** uygulamasını hesap olmadan doğrudan televizyona ücretsiz kurabilirsiniz. Samsung (Tizen), LG (webOS), Apple TV (tvOS) ve Roku’ya uygulamamız kurulamaz; bu yüzden aşağıda anlatılan HDMI yansıtma, yönlendirici veya diğer seçenekleri kullanın.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.tr.html">Proxy Workbench’i indir</a></p>

## Android TV, Google TV veya Fire TV’ye nasıl kurulur

1. TV’nizdeki **Ayarlar → Hakkında** bölümünden sistemi kontrol edin ([marka kılavuzu](tv-brands.tr.md)). Android 8 veya daha yenisi ya da Fire OS 7 veya daha yenisi gerekir ([Fire TV kılavuzu](fire-tv.tr.md)).
2. APK dosyasını (`android-arm64.apk`, reddedilirse `android-armv7.apk`) [indirme sayfasından](https://proxyworkbench.com/download.tr.html) TV tarayıcısı/Downloader, USB bellek veya bir Android telefondan **Wi-Fi ile paylaş** ile TV’ye aktarın ([ayrıntılar](android-tv.tr.md)).
3. Geliştirici seçeneklerini açın (Derleme numarası veya cihaz adı üzerindeyken 7 kez Tamam tuşuna basın) ve tarayıcınız, Downloader veya dosya yöneticiniz için bilinmeyen uygulama kurulumuna izin verin.
4. **Workbench VPN** uygulamasını kurup açın. Odak **Bağlan** üzerindedir: **Tamam** tuşuna basın, **Anladım, bağlan** veya **Yabancıların sunucuları olmadan** seçeneğini belirleyin ve Android’in VPN isteğini onaylayın.
5. Ardından bilinmeyen uygulamalar iznini kapatın. Yeniden başlatma sonrasında Her zaman açık VPN istiyorsanız **Daha fazla → Otomatik aç** seçeneğini kullanın.

Ücretsiz sunucular yabancılar tarafından işletilir ve video sırasında kopabilir: bunlar üzerinden hassas hesaplara giriş yapmayın ([Ne kadar güvenli?](is-it-safe.tr.md)). Düzenli günlük izleme için [kendi sunucunuz](own-server.tr.md) daha iyi çalışır.

## Uygulamayı Samsung, LG veya Apple TV’ye kurabilir miyim?

Hayır. Tüketici tipi Samsung (Tizen), LG (webOS), Apple TV (tvOS), Roku, VIDAA ve Titan OS modelleri Android APK çalıştıramaz. Bir bilgisayardan HDMI kablosu veya tam ekran yansıtma, [kendi sunucunuzla](tv-console-router.tr.md) bir yönlendirici, Linux [ev ağ geçidi](home-gateway.tr.md) veya tvOS 17+ üzerinde ücretsiz bir App Store VPN’i kullanın ([Samsung ve LG](tv-samsung-lg.tr.md), [Apple TV](apple-tv.tr.md)).

## TV kutuma hangi APK dosyası uyar?

Önce `android-arm64.apk` dosyasını deneyin. TV veya kutu uyumsuz diyerek reddederse aynı [indirme sayfasından](https://proxyworkbench.com/download.tr.html#android) `android-armv7.apk` dosyasını kurun.

## Telefondaki bir video oynatıcıdan yayınlamak (cast) telefonun VPN’ini kullanır mı?

Genelde hayır. Bir video oynatıcıdaki yayınla veya AirPlay düğmesi, TV’ye videoyu doğrudan yüklemesini söyler ve telefonun VPN’ini atlar. Bunun yerine tüm ekranı yansıtın veya HDMI üzerinden bir bilgisayar bağlayın (bazı ücretli servisler yansıtmayı engeller).

## İşe yaramadıysa

- **APK kurulmuyor.** Android 8 veya daha yenisini doğrulayın ve `android-armv7.apk` dosyasını deneyin.
- **Android VPN isteği görünmüyor.** Bazı TV kutuları sistemin VPN onay penceresini kaldırmıştır. Bunun yerine HDMI kablosu veya yönlendirici kullanın.
- **Elle proxy paylaşımı durduktan sonra TV’de internet kesildi.** TV’nin ağ ayarlarında elle girilen proxy’yi kapatın.
- **Ücretsiz sunucularda video takılıyor veya duruyor.** Başka bir ülkeye geçin veya [kendi sunucunuzu](own-server.tr.md) kullanın.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
