---
layout: guide
lang: tr
title: "Bilgisayarda Telegram'ı yeniden çalıştırın"
description: "Uygulama açıkken Telegram mesajları anahtarsız ve sunucusuz çalışsın."
entrance: open
order: 4
---

# Bilgisayarda Telegram'ı yeniden çalıştırın

[English](telegram.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **3.3.3'ten yeni bir sürüm gerekiyor.** Sürüm numarası, uygulama sayfasının en altında yazar. [Sürümler listesinde](https://github.com/DavidVoitenko/proxy-workbench/releases) daha yenisi yoksa bu düğmeler uygulamaya henüz gelmemiş demektir.
<!-- {% endcomment %} -->

Anahtar da sunucu da gerekmez. Uygulama, mesajları Telegram'ın kendi web sitesinin kullandığı adres üzerinden taşır, yani araya yabancı birinin sunucusu girmez. Telegram mesajlarınızı her zamanki gibi kendisi şifreler. Bu yol mesajlar içindir. Aramalar için [anahtar](i-have-a-key.tr.md) gerekir.

**Size gereken düğme: Telegram için aç**

## Ne yapmalısınız

1. Proxy Workbench'i açın ve solda **Açık internet** bölümünü seçin. İlk seferinde **Engellenen siteleri açmak** seçeneğine tıklayın. Uygulama sizde henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.html) ve [güvenle açın](../download-warnings.md#if-your-system-warns-about-a-download).
2. **Kendi anahtarınız olmadan**, ardından **Telegram** başlığına tıklayın.
3. **Telegram için aç** düğmesine tıklayın. Düğmenin yazısı **Telegram’da aç** olur.
4. **Telegram’da aç** düğmesine tıklayın. Tarayıcı Telegram'ın açılıp açılmayacağını sorarsa kabul edin.
5. Telegram, adresi `127.0.0.1` olan bir vekil sunucu (proxy) hakkında küçük bir pencere gösterir. Bu sizin kendi bilgisayarınızdır. **Vekil Sunucuya Bağlan** düğmesine tıklayın. Birkaç saniye içinde sohbetleriniz güncellenmeye başlar.

<!-- screenshot: ../assets/screenshots/open/telegram-on.png | alt: Telegram açık, Telegram’da aç düğmesi görünüyor -->

Proxy Workbench, Telegram hesabınızın kodunu veya parolasını asla istemez.

Telegram'ı kullandığınız sürece uygulama açık kalsın. Tarayıcıdaki sayfasını kapatabilirsiniz: saatin yanındaki simgesinin menüsünden **Çıkış (Quit)** seçeneğini seçene kadar çalışmaya devam eder. Bu yalnızca bu bilgisayardaki Telegram için geçerlidir. Telefon için [Android](phone-android.tr.md) veya [iPhone](phone-iphone.tr.md) sayfasına bakın.

## Artık gerekmediğinde

Telegram'da **Ayarlar → Gelişmiş → Bağlantı türü** bölümünü açın ve **Vekil sunucuyu kapat** seçeneğini seçin. Proxy Workbench'i silip bu adımı unutursanız Telegram onu aramaya devam eder ve bağlanmaz.

## İşe yaramadıysa

- **Telegram sürekli bağlanmaya çalışıyor.** Uygulamada **Kapat** düğmesine, sonra yeniden **Telegram için aç** ve **Telegram’da aç** düğmelerine tıklayın.
- **Uygulamayı kapattıktan sonra Telegram çalışmaz oldu.** Uygulamayı yeniden başlatın veya proxy'yi yukarıda anlatıldığı gibi kapatın.
- **Hiçbir şey işe yaramıyor.** Ağınız Telegram'ın web sitesini de engelliyor olabilir. O zaman [anahtar](i-have-a-key.tr.md) veya [anahtarsız başka bir yol](no-key.tr.md) gerekir.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
