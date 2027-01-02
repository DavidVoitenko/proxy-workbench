---
layout: guide
lang: tr
title: "Tablet için VPN: Android ve iPad"
description: "Android tablete (Android 8 veya sonrası) Workbench VPN yükleyin ya da iPad’de açık listemizle ücretsiz bir App Store uygulaması kullanın."
entrance: open
order: 3.5
---

# Tablet için VPN: Android ve iPad

[English](tablet.md)

Evet, tabletlerde çalışır. Android tablet (Android 8 veya daha yeni) ücretsiz **Workbench VPN** uygulamamızı doğrudan çalıştırır. iPad (iPadOS 15 veya daha yeni) açık sunucu listemizle ücretsiz bir App Store uygulaması üzerinden ya da bilgisayar veya Android telefon üzerinden bağlanır.

**İhtiyacınız olan düğme: Bağlan**

## Android tablette

Android 8 veya daha yeni bir sürüm gerekir, hesap gerekmez.

1. Tablette [indirme sayfasını](https://proxyworkbench.com/download.tr.html#android) açın ve Android dosyasına (`.apk`) dokunun. Önce `ARM64` sürümünü indirin; tablet reddederse `ARMv7` (Chromebook veya emülatörde `x86-64`) kullanın.
2. İndirilen dosyayı açın. İstendiğinde tarayıcınızın uygulama yüklemesine izin verin, ardından **Yükle** seçeneğine dokunun.
3. **Workbench VPN**’i açın, **Başla**, ardından **Bağlan** seçeneğine dokunun.
4. Ücretsiz yabancı sunucuları dahil etmek için **Anladım, bağlan** seçeneğini, atlamak için **Yabancıların sunucuları olmadan** seçeneğini seçin.
5. Android VPN izin isteğini onaylayın ([Google](https://support.google.com/android/answer/9089766)).
6. **Bağlandı** yazmasını bekleyin, ardından Android ayarlarında tarayıcınız için bilinmeyen uygulama yükleme iznini kapatın.

Android yükleme hataları (Samsung **Auto Blocker** dahil), USB ile yükleme ve ek seçenekler için [Engelli siteleri Android telefonda açın](phone-android.tr.md#does-not-install) sayfasına bakın.

## iPad’de

Kendi uygulamamız App Store’da yoktur. Bunun yerine ücretsiz bir üçüncü taraf uygulama (bu proje dışında yapılmıştır) yükleyin ve 3 saatte bir denetlenen açık sunucu listemizi ekleyin:

1. [App Store](https://apps.apple.com/app/id6596777532)’dan **Hiddify Proxy & VPN** yükleyin (geliştirici: Holistic Resilience, iPadOS 15.5 veya daha yeni). Bölgenizde yoksa [App Store](https://apps.apple.com/app/id6472431552)’dan **Karing** yükleyin (geliştirici: Supernova Nebula LLC, iPadOS 15.0 veya daha yeni).
2. iPad’de [sunucular sayfasını](https://proxyworkbench.com/servers.tr.html) açın ve **Ülkeler** bölümüne kadar kaydırın.
3. Hiddify’da kendi ülkeniz dışındaki herhangi bir ülke satırında **Hiddify**’a dokunun, **Profil ekle?** → **Tamam** onayını verin ve **Bağlanmak için dokunun** düğmesine basın. Karing’de **Bağlantıyı kopyalayın** düğmesine dokunun ve [iPhone ve iPad kılavuzundaki](iphone-without-computer.tr.md#hiddify-app-storeunuzda-yoksa) gibi içe aktarın.
4. iPadOS sorduğunda VPN yapılandırmasına izin verin ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)) ve **Bağlandı** yazmasını bekleyin.

iPad’i [bilgisayar üzerinden](phone-iphone.tr.md) veya [Android telefondan](android-hotspot-vpn.tr.md) da bağlayabilirsiniz.

## Bilmeniz gerekenler

- Ücretsiz sunucular yabancılara aittir ve sahipleri hangi siteleri açtığınızı görür. Siteler ve videolar için uygundur; parolalar, bankacılık veya belgeler için uygun değildir. [Ne kadar güvenli?](is-it-safe.tr.md) sayfasına bakın.
- Kendi sunucularınızı Android cihazlar arasında taşımak için **Daha fazla → Başka telefona aktar** yolunu kullanın (tabletlerde de çalışır).
- Ücretsiz sunucular kalıcı değildir; zamanla kapanabilir. Her gün düzenli bir bağlantı için [kendi sunucunuzu](i-have-a-key.tr.md) veya [kendi proxy’nizi](own-proxy.tr.md) ekleyin.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
