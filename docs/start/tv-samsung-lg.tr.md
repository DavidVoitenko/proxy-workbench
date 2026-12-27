---
layout: guide
lang: tr
title: "VPN ile Samsung ve LG televizyonlar"
description: "Tizen veya webOS üzerine bizim VPN uygulamamız yüklenmez. Ev ağ geçidini ya da TV yanındaki bir bilgisayar veya telefonu kullanın."
entrance: open
order: 20.3
---

# VPN ile Samsung ve LG televizyonlar

[English](tv-samsung-lg.md)

Samsung televizyonlar Tizen, LG televizyonlar webOS çalıştırır. Uygulamamız bunlara yüklenemez. Ağ ayarları adres, alt ağ maskesi, ağ geçidi ve DNS girmenize izin verir ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), ancak HTTP proxy için bir menüleri yoktur; bu yüzden programımızdan alınan adres ve bağlantı noktası girilemez.

## Ev ağ geçidi üzerinden

**Gerekli olan:** her zaman açık ve yönlendiriciye kabloyla bağlı bir Linux bilgisayar. Önce [ağ geçidini kurun](home-gateway.tr.md); TV için gereken dört sayıyı gösterecektir.

1. Samsung: Settings → General (veya Connection) → Network → Network Status → IP Settings bölümünü açın. IP ve DNS ayarlarını Enter manually olarak seçin.
2. webOS 6 veya daha yeni LG: All Settings → General → Network bölümünü açın, kablolu veya Wi-Fi bağlantısını seçin, ardından Edit (Wi-Fi için: Advanced Wi-Fi Settings) seçeneğine basın. Set Automatically ayarını kapatın. Eski modellerde All Settings → Network veya Connection bölümünden başlayın.
3. Ağ geçidinin gösterdiği IP adresi, alt ağ maskesi, ağ geçidi ve DNS değerlerini girip bağlanın.
4. Geri dönmek için her şeyi yeniden otomatik yapın.

Yönlendiricide [IPv6’yı da kontrol edin](home-gateway.tr.md#ipv6yı-denetleyin); yoksa trafiğin bir kısmı VPN dışından geçer.

<a id="through-a-windows-computer"></a>

## Windows bilgisayar üzerinden

TV bilgisayarın kendi Wi-Fi ağına bağlanır.

1. Proxy Workbench’te **İnternet** bölümünü seçin, **Bağlan** düğmesine basın, **Tüm yöntemler ve ayarlar** bölümünü açın ve **Tüm bilgisayar** seçeneğini açın. Windows sorduğunda **Evet** deyin.
2. Windows’ta **Ayarlar → Ağ ve internet → Mobil etkin nokta** bölümünü açın ve etkinleştirin.
3. TV’de o Wi-Fi ağına bağlanın.

Bazı Windows sürümleri normal bağlantıyı VPN dışından paylaşır. TV hâlâ normal ülkenizi gösteriyorsa ağ geçidini veya [bilgisayardan bir kabloyu](xbox.tr.md#windows-bilgisayardan-ethernet-kablosu) kullanın.

## Bilgisayar veya telefon ekranını gösterin

Bu durumda video kendi VPN’i üzerinden cihazınızda oynatılır, TV yalnızca görüntüyü gösterir.

- En basit yöntem bilgisayardan bir HDMI kablosudur.
- Kablosuz: Windows’tan [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display) tuşlarına basın, Mac’ten [ekran yansıtmayı](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac), telefondan [Samsung ekran yansıtmayı](https://www.samsung.com/us/support/answer/ANS10001896/) veya [LG ekran yansıtmayı](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809) kullanın. Her model bunların hepsini desteklemez.
- Tüm ekranı yansıtın. Video içindeki yayınlama düğmesi, videoyu TV’nin kendisinin VPN dışından yüklemesine neden olur.
- Yansıtma bir VPN ayarı hatası verirse Samsung VPN’i kapatmanızı önerir. Bu durumda kablo kullanın. Bazı ücretli hizmetler yansıtmaya izin vermez.

Telefon etkin noktası işe yaramaz: telefon uygulamamız VPN’i adres ve bağlantı noktası üzerinden paylaşır ve bu televizyonlarda bunları girecek bir yer yoktur.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
