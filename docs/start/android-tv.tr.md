---
layout: guide
lang: tr
title: "Android TV, Google TV, TV kutuları, Samsung ve LG"
description: "Uygulamayı Android TV, Google TV ve Fire TV'ye nasıl yükleyeceğinizi ve Android olmayan TV'lerde ne yapabileceğinizi öğrenin."
entrance: open
order: 18.4
---

# Android TV, Google TV, TV kutuları, Samsung ve LG

[English](android-tv.md)

Android TV, Google TV, TV kutuları ve Fire TV'ye (APK yüklenebiliyorsa) uygulamayı doğrudan TV'ye kurabilirsiniz. Android olmayan TV'lerde varsa proxy ayarını, HDMI kablosunu veya yönlendiriciyi kullanın.

**Size gereken düğme: Bağlan**

## Android TV, Google TV, TV kutusu veya Fire TV'de

Android 10 veya daha yeni bir sürüm gerekir. `android-arm64.apk` dosyasını indirin. TV bunu kabul etmezse `android-armv7.apk` dosyasını indirin. [Hangi dosyayı indireceğinizi öğrenin](../phone/personal-vpn-android.md#which-file-to-take).

### APK'yı TV'ye nasıl aktarabilirsiniz

- **TV'deki tarayıcı veya Downloader ile.** TV'de tarayıcıyı ya da Downloader uygulamasını açın, [indirme sayfasına](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) gidin ve Android APK'sını indirin.
- **USB belleğiyle.** APK'yı bilgisayara indirin, USB belleğe kopyalayın, belleği TV'ye takın ve dosya yöneticisinde dosyayı açın.
- **Android telefondan Wi-Fi ile paylaşarak.** Telefonda **Workbench VPN**'i açın, **Daha fazla → Uygulamayı paylaşın → Wi-Fi ile paylaş**'a dokunun. Aynı Wi-Fi ağındaki TV tarayıcısında veya Downloader'da telefonda gösterilen adresi açın, kodu girin ve internet olmasa da APK'yı indirin.

### Kuruluma izin verin ve uzaktan kumandayla bağlanın

Menü adları sistem sürümüne göre biraz değişebilir.

- Android TV ve Google TV'de **Ayarlar → Uygulamalar → Güvenlik ve kısıtlamalar** bölümünü (veya **Özel uygulama erişimi → Bilinmeyen uygulamaları yükle** seçeneğini) açın. Tarayıcıya, Downloader'a ya da dosya yöneticisine izin verin. Bu seçenek görünmüyorsa **Ayarlar → Sistem → Hakkında** bölümünü açın, **Android TV OS derlemesi** satırında 7 kez OK'e basın ve yeniden kontrol edin.
- Fire TV'de **Ayarlar → My Fire TV** (veya **Cihaz ve Yazılım**) **→ Hakkında** bölümünü açın. Geliştirici Seçenekleri'ni açmak için cihaz adında Seç düğmesine 7 kez basın. Ardından Downloader veya tarayıcı için **Bilinmeyen uygulamaları yükle** (veya **Bilinmeyen kaynaklardan uygulamalar**) seçeneğini açın.

1. APK'yı yükleyin ve TV'deki uygulama listesinden **Workbench VPN**'i açın.
2. Açık renkli çerçeve, seçili öğeyi gösterir. İlk olarak büyük **Bağlan** düğmesi seçilidir; **Tamam** düğmesine basın.
3. Ok tuşlarıyla **Anladım, bağlan** veya **Yabancıların sunucuları olmadan** seçeneğini belirleyin, ardından Android'in VPN izni isteğini onaylayın. Geri düğmesi önceki ekrana döner. Son satırın altına inmek, alttaki sekmelere götürür.
4. Kurulumdan sonra tarayıcı veya Downloader için bilinmeyen uygulama yükleme iznini kapatın.
5. TV yeniden başladıktan sonra VPN'in otomatik açılması için **Daha fazla → Otomatik aç**'ı açın ve Android ayarlarından **Her zaman açık VPN**'i etkinleştirin.

Uygulama doğrudan TV'de çalışırken mağaza, videolar, indirmeler ve uygulamalar VPN üzerinden geçer. **Daha fazla → VPN kullanan uygulamalar** bölümünde kapattığınız uygulamalar doğrudan internete çıkar. Seçilen sunucu UDP'ye izin veriyorsa çevrimiçi oyunlar UDP üzerinden çalışır.

## Android olmayan TV'ler: Samsung, LG ve diğerleri

Ev tipi Samsung (Tizen) ve LG (webOS) TV'lerin çoğunda ağ menüsünde proxy ayarı yoktur; yalnızca IP ve DNS ayarları bulunur. Elle proxy ayarı yalnızca bazı eski veya ticari modellerde vardır.

- **TV'de proxy ayarı varsa.** VPN'i Android telefondan (**Daha fazla → VPN'yi TV ile paylaş**) veya bilgisayardan (**Telefon ve diğer cihazlar → TV ve oyun konsolu**) paylaşın. TV'nin proxy menüsüne adresi ve bağlantı noktasını girin, kullanıcı adı ile parola alanlarını boş bırakın ve **Evet, izin ver**'e basın. Proxy üzerinden mağaza, videolar ve indirmeler geçer. UDP kullanan çevrimiçi oyunlar ve TV proxy'sini yok sayan uygulamalar bu yolu kullanmaz. Paylaşım durduğunda TV'deki proxy'yi kapatın; yoksa TV internete bağlanamaz.
- **HDMI kablosu.** Proxy Workbench çalıştıran bilgisayarı HDMI kablosuyla TV'ye bağlayın ve videoyu bilgisayarda açın. Video oynatıcıdaki yayın düğmesi işe yaramaz; videoyu TV'nin kendisi VPN dışında yükler. Bunun yerine ekranın tamamını yansıtın (bazı ücretli hizmetler ekran yansıtmayı yasaklar).
- **Yönlendirici.** WireGuard veya OpenClash kullanan bir yönlendirici ve [kendi sunucunuz](i-have-a-key.tr.md) bilgisayar kapalıyken de çalışır. [TV, oyun konsolu veya yönlendirici](tv-console-router.tr.md) kılavuzuna bakın.

## Çalışmadıysa

- **APK yüklenmiyor.** `android-armv7.apk` dosyasını deneyin ve cihazda Android 10 veya daha yeni bir sürüm olduğundan emin olun.
- **TV kutusunda Android VPN izni isteği görünmüyor.** Bazı TV kutuları bu iletişim penceresini kaldırır ve uygulama bunu bildirir. Bunun yerine HDMI kablosu veya yönlendirici kullanın.
- **Samsung veya LG'de proxy menüsü yok.** Tizen ve webOS kullanan ev tipi modellerde bu normaldir. HDMI kablosu veya yönlendirici kullanın.
- **Paylaşım durduktan sonra TV internete bağlanamıyor.** TV'nin ağ ayarlarında elle girilen proxy'yi kapatın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [proje ekibine yazın](https://github.com/DavidVoitenko/proxy-workbench/discussions).
