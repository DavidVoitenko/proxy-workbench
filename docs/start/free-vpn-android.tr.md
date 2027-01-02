---
layout: guide
lang: tr
title: "Kayıtsız ücretsiz Android VPN (APK)"
description: "Workbench VPN'i Android 8 veya daha yeni sürümlere hesap, reklam ve gereksiz izin olmadan doğrudan APK ile yükleyin."
entrance: open
order: 63
---

# Kayıtsız ücretsiz Android VPN (APK)

[English](free-vpn-android.md)

**Workbench VPN**, Android 8 veya daha yeni telefon ve tabletler için ücretsiz, açık kaynaklı (GPL-3.0) bir uygulamadır. Hesap istemez, reklam göstermez, bilgisayar gerektirmez ve tek dokunuşla bağlanmanızı sağlar.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.tr.html">Proxy Workbench’i indir</a></p>

## Android'de nasıl yüklenir ve bağlanılır

1. Telefonunuzda [indirme sayfasını](https://proxyworkbench.com/download.tr.html#android) açın ve `.apk` dosyasını indirin. `ARM64` neredeyse tüm modern telefonlara uyar; daha eski cihazlar ve bazı TV kutuları `ARMv7` ister.
2. Dosyayı açın. Android sorduğunda tarayıcınızın uygulama yüklemesine izin verin ve **Yükle** seçeneğine dokunun.
3. **Workbench VPN** uygulamasını başlatın, **Başla**, ardından **Bağlan** seçeneğine dokunun. Ücretsiz sunucular hakkındaki notu okuyun ve **Anladım, bağlan** veya **Başkalarının sunucuları olmadan** seçeneğini seçin.
4. Android’in VPN isteğini onaylayın. **Bağlandı** yazısını gördüğünüzde ihtiyacınız olan siteyi veya uygulamayı açın.
5. Ardından Android ayarlarını açın, “bilinmeyen uygulamalar” diye arayın ve tarayıcınız için yükleme iznini kapatın.

**Ülkeler**, **Ne için** (Video, Aramalar, Oyunlar, Yapay zekâ), **Mühürlü** ve **Çift** koruma ile **VPN’i paylaş** dahil tam kılavuz: [Android telefon kılavuzu](phone-android.tr.md). Ücretsiz sunucular yabancılara aittir: bunlar üzerinden bankacılık işlemlerinden ve parola girmekten kaçının ([Ne kadar güvenli?](is-it-safe.tr.md)).

## Uygulama neden Google Play yerine APK olarak sunuluyor?

Uygulama, GitHub Releases üzerinde SHA-256 sağlama toplamlarıyla birlikte imzalı bir APK olarak, mağaza hesabı veya reklam olmadan yayınlanır. Her zaman yalnızca projenin indirme sayfasından indirin, sohbetlerden almayın. Android doğrulanmamış uygulamalar için geliştirici doğrulaması isterse [kabloyla yüklemeyi](phone-android.tr.md#by-cable) de kullanabilirsiniz.

## Hangi Android sürümü ve izinleri gerekir?

Android 8 veya daha yenisi gerekir. Yalnızca VPN izni, QR kodu taradığınızda kamera izni ve kendi güncellemelerini yükleme izni ister. Kişiler, konum, dosyalar veya mesajlar için asla izin istemez ([izin açıklamaları](android-permissions.tr.md)).

## Bankacılık uygulamamı VPN dışında nasıl tutarım?

**Daha fazla → VPN kullanan uygulamalar** bölümünü açın ve listede bankacılık uygulamanızı kapatın. Uygulamaları ada göre arayabilir, Android Auto, SMS/RCS veya Wi-Fi aramalarını VPN dışında tutabilirsiniz.

## İşe yaramadıysa

- **Samsung kurulumu engelliyor.** Kurulum sırasında **Ayarlar → Güvenlik ve gizlilik** bölümünde **Otomatik Engelleyici** seçeneğini kapatın, ardından yeniden açın.
- **“Paket ayrıştırılırken bir sorun oluştu.”** **Ayarlar → Telefon hakkında** bölümünü kontrol edin: Android 8 veya daha yenisi gerekir. Daha eski telefonlar bir bilgisayardan paylaşılan VPN’i kullanabilir ([ayrıntılar](tv-console-router.tr.md)).
- **“Uygulama telefonunuzla uyumlu olmadığı için yüklenemedi.”** İndirme sayfasındaki `ARMv7` APK’sını (veya Chromebook ya da emülatör için `x86-64`) deneyin.
- **Başka bir VPN çalışıyor.** Android aynı anda yalnızca tek bir VPN’e izin verir. Önce diğer uygulamanın bağlantısını kesin.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
