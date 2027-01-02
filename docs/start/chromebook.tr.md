---
layout: guide
lang: tr
title: "Chromebook’ta VPN: proxy veya Android uygulaması"
description: "Bir Chromebook’u telefon veya bilgisayar proxy’si üzerinden bağlayın ya da yönetilmeyen bir cihazda Linux ve ADB ile Workbench VPN kurun."
entrance: open
order: 3.6
---

# Chromebook’ta VPN: proxy veya Android uygulaması

[English](chromebook.md)

Chromebook’ta VPN kullanmak istiyorsunuz ancak ChromeOS `.apk` dosyalarını bir Android telefon gibi yalnızca dokunarak kurmaz.

## En basit yol: telefondan veya bilgisayardan proxy

Linux veya geliştirici ayarları gerekmez ([ChromeOS Wi-Fi ayarları](https://support.google.com/chromebook/answer/1047420)):

1. Aynı Wi-Fi ağında (misafir ağı değil) bir [Android telefondan](share-from-phone.tr.md) veya [bilgisayardan](tv-console-router.tr.md) paylaşımı başlatın.
2. Chromebook’ta sağ alttaki saate tıklayın → Settings → Network → Wi-Fi → ağınızın adı.
3. Proxy bölümünü genişletin. Otomatik yapılandırma için paylaşım ekranında sunuluyorsa `/proxy.pac` bağlantısının tamamını yapıştırın, ardından 5. adıma geçin.
4. Elle yapılandırma için Use the same proxy for all protocols seçeneğini işaretleyin. Android telefonda veya bilgisayarda gösterilen **Adres** ve **Bağlantı noktası** değerlerini girin; kullanıcı adı ve parolayı boş bırakın.
5. Bir site açın ve Android telefonda **Evet** seçeneğine dokunun veya bilgisayarda **Evet, izin verin** seçeneğine basın.

Proxy’yi yok sayan uygulamalar gerçek adresinizi gösterebilir. İşiniz bittiğinde önceki proxy ayarlarını geri yükleyin.

## Android uygulamasını Linux ve ADB ile kurun

[Android uygulamalarını](https://support.google.com/chromebook/answer/7021273) ve [Linux’u](https://support.google.com/chromebook/answer/9145439) destekleyen kişisel (yönetilmeyen) bir Chromebook’ta [ADB hata ayıklama](https://chromeos.dev/en/android-environment/deploying-apps) yoluyla Workbench VPN kurabilirsiniz:

ADB’yi açmadan önce yerel dosyalarınızı yedekleyin. Daha sonra kapatmak fabrika ayarlarına sıfırlama (Powerwash) gerektirebilir.

1. Settings → Developers → Linux development environment bölümünü açın ve Turn on seçeneğini seçin.
2. Linux development environment altında Develop Android apps bölümünü açın ve ADB debugging ayarını açın. Chromebook yeniden başlar.
3. `.apk` dosyasını [indirme sayfasından](https://proxyworkbench.com/download.tr.html#android) indirin: Intel/AMD Chromebook’lar için `x86-64`, ARM Chromebook’lar için `ARM64` seçin. Dosyayı Linux files içine kaydedin.
4. Linux terminalinde gerekirse `adb` paketini kurun. `adb connect arc` komutunu çalıştırın, istemi onaylayın ve `adb install filename.apk` komutunu çalıştırın.
5. Başlatıcıdan Workbench VPN’i açın, önce **Başla**, sonra **Bağlan** seçeneğine dokunun.

Okul veya iş Chromebook’ları çoğu zaman hem proxy değişikliklerini hem de ADB’yi engeller.

## İşe yaramadıysa

- ADB seçeneği yok veya gri renkte. Yönetilen okul veya iş Chromebook’ları yerel ADB’yi kapatır; izin veriliyorsa proxy yöntemini veya [kendi sunucunuzu kullanan bir yönlendirici](home-router.tr.md) kullanın.
- Uygulama kurulmuyor. Dosyanın işlemciyle (`x86-64` veya `ARM64`) eşleştiğinden emin olun.
- Gizlilik notu. Yabancıların ücretsiz sunucuları üzerinden parola girmeyin ve bankacılık açmayın ([Ne kadar güvenli?](is-it-safe.tr.md)).

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
