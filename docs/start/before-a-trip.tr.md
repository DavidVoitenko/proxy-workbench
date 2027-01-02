---
layout: guide
lang: tr
title: "Yolculuğa çıkmadan önce hazırlanın"
description: "Normal internetiniz hâlâ çalışırken uygulamayı, sunucu yedeğini ve çevrimdışı dosyaları kaydedin."
entrance: open
order: 35
---

# Yolculuğa çıkmadan önce hazırlanın

[English](before-a-trip.md)

İndirme sayfasının veya her zamanki sunucuların engellenebileceği bir yolculuğa çıkıyorsunuz; bu yüzden uygulamayı ve çalışan sunucuları önceden hazır bulundurmak istiyorsunuz.

## Tek tıkla yolculuk paketi oluşturun

1. **Araçlar** bölümünü açın ve **Yolculuk paketi** düğmesine basın.
2. Gideceğiniz ülkeyi, kayıt biçimini (**ZIP arşivi** veya **Klasör**) ve ihtiyacınız olan kurulum dosyalarını (Windows, Mac, Linux, Android) seçin. iPhone kullanıyorsanız **iPhone kurulum dosyalarını ekle** seçeneğini işaretli bırakın.
3. **Boyut ve içeriği göster** düğmesine basın. Uygulama herhangi bir şey indirmeden önce toplam boyutu, indirilecek boyutu ve doğrulama yöntemini gösterir. Bu bilgisayarda zaten doğrulanmış kurulum dosyaları yeniden indirilmeden kullanılır.
4. **Paketi oluştur** düğmesine basın. Uygulama şunları yapar:
   - seçtiğiniz ülkeye öncelik veren güncel imzalı sunucu listelerini (`servers/`) ve şifreli bir `.pwopen` dosyası kaydeder (parola ayrıca gösterilir ve paketin içine **kaydedilmez**);
   - seçilen kurulum dosyalarını indirir, sürümün SHA-256 sağlama toplamlarıyla karşılaştırır ve her dosyanın türünü kontrol eder (`installers/`);
   - iPhone profillerini ekler (`iphone/`: sing-box JSON ve Clash YAML);
   - kendi dilinizde kısa bir not (`README-<lang>.html` ve `README-<lang>.txt`) ve `SHA256SUMS.txt` dosyası oluşturur.
5. `.pwopen` parolasını ayrı bir kâğıda yazın ve klasörü veya ZIP dosyasını bir USB belleğe ya da telefona kopyalayın.

Aynı araç komut satırından da çalışır (`XX` yerine iki harfli ISO ülke kodunu yazın):

```sh
proxy-workbench unblock tripkit plan XX --platform windows-x64 --format zip --lang en
proxy-workbench unblock tripkit build XX --platform windows-x64 --format zip --lang en --yes
proxy-workbench unblock tripkit verify path/to/kit.zip
```

Zaten bir `.pwpack` dosyanız varsa ([Uygulamayı internet olmadan paylaşın](without-internet.tr.md)), yeniden indirmeden paket oluşturmak için `--pack file.pwpack` seçeneğini ekleyin.

## Elle yapılan adımlar

1. Normal internetiniz varken bilgisayarınızda ve Android telefonunuzda Proxy Workbench'i güncelleyin. Kurulum dosyasını [indirme sayfasından](https://proxyworkbench.com/download.tr.html) bir USB belleğe veya telefona kaydedin ve [sağlama toplamını karşılaştırın](../program/download-warnings.md).
2. **İnternet → Ülke** (Android'de: **Ülkeler**) bölümünü açın, ihtiyacınız olabilecek birkaç ülkeyi deneyin ve uygulamanın önce onları denemesi için çalışan sunuculardaki yıldıza dokunun ([Ülke seçin](choose-country.tr.md)).
3. Normal bir Wi-Fi ağında yedek oluşturun: bilgisayarda **Bağlan** düğmesine bir kez basın ve uygulamanın 200'e kadar sunucu kaydetmesi için **Anladım, bağlanın** ile ücretsiz sunuculara izin verin; Android'de **Daha fazla → Kısıtlı ağlar** bölümünü açıp **Hazırla** seçeneğine dokunun ([Yalnızca izin verilen siteler açılıyor](allowed-sites-only.tr.md)).
4. Kendi sunucunuz varsa **Kendi proxy’m var** altından ekleyin ve bağlandığını doğrulayın ([Kendi sunucunuzu bağlayın](i-have-a-key.tr.md)). Ücretsiz sunucular gelip geçicidir; parolalar veya bankacılık için güvenli değildir.
5. **Tüm yöntemler ve ayarlar → Uygulamayı paylaşın → GitHub açılmıyor mu? → İnternet olmadan ver → Dosya oluştur** yolunu izleyerek çevrimdışı bir `.pwopen` yedek dosyası oluşturun ve parolayı ayrı bir kâğıda yazın ([Uygulamayı internet olmadan paylaşın](without-internet.tr.md)).
6. Kafelerde ve otel Wi-Fi ağlarında otomatik koruma istiyorsanız **Tüm yöntemler ve ayarlar → Bağlantıdan geçecek siteleri seçin → Yabancı ağlar** bölümünü açın ve **Benim olarak işaretlemediğim ağlarda VPN’i aç** seçeneğini etkinleştirin. Seyahatten önce yerel kuralları kontrol edin ([Bulunduğunuz yerde VPN yasal mı?](is-vpn-legal.tr.md)).

## İşe yaramadıysa

- **Yedek boş veya güncel değil.** Yola çıkmadan önce normal Wi-Fi ağında bilgisayarda ücretsiz sunuculara bir kez izin verin ya da Android'de **Hazırla** seçeneğine yeniden dokunun.
- **Vardıktan sonra indirme sayfası açılmıyor.** USB belleğinizden ya da `.pwopen` dosyasından kurulum yapın veya uygulamayı ikinci bir cihazdan Wi-Fi üzerinden paylaşın ([Uygulamayı internet olmadan paylaşın](without-internet.tr.md)).
- **Gideceğiniz yer VPN kullanımını kısıtlıyor.** Önce yerel yasaları kontrol edin ve gereken yerlerde uygulamayı kapalı tutun ([Bulunduğunuz yerde VPN yasal mı?](is-vpn-legal.tr.md)).

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
