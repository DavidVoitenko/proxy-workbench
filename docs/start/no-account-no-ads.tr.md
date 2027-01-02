---
layout: guide
lang: tr
title: "Kayıt, reklam veya kimlik olmadan VPN"
description: "Proxy Workbench hesap istemez, reklam göstermez; pasaport, e-posta veya telefon istemez. Adım adım bağlanın ve neleri kontrol edeceğinizi bilin."
entrance: open
order: 4.2
---

# Kayıt, reklam veya kimlik olmadan VPN

[English](no-account-no-ads.md)

Proxy Workbench ve **Workbench VPN** kayıt istemez, reklam göstermez; belge, e-posta, telefon numarası, banka kartı veya yaş doğrulaması sormaz. Uygulamayı indirin, açın ve **Bağlan** düğmesine basın.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.tr.html">Proxy Workbench’i indir</a></p>

## Kayıt olmadan nasıl bağlanılır

1. Bilgisayarınız için Proxy Workbench’i veya Android için **Workbench VPN** uygulamasını [indirme sayfasından](https://proxyworkbench.com/download.tr.html) indirin. Windows ve Mac’te önce SHA-256 sağlama toplamını doğrulayın ([indirme uyarıları](../program/download-warnings.md#if-your-system-warns-about-a-download)).
2. Uygulamayı doğrudan açın: kayıt ekranı, e-posta formu veya ödeme adımı yoktur.
3. **Bağlan** düğmesine basın. Ücretsiz sunucularla ilgili ilk açılış notunu okuyun, ardından **Anladım, bağlanın** düğmesine (veya bunları atlamak için **Yalnızca başkalarının sunucuları olmadan** düğmesine) dokunun.
4. **Bağlandınız** (veya Android’de **Bağlandı**) yazmasını bekleyin. İşiniz bittiğinde **Bağlantıyı kes** düğmesine basın.

iPhone veya iPad için [iPhone’da bilgisayarsız ücretsiz VPN](iphone-without-computer.tr.md) sayfasına bakın. Masaüstü yazılımı kurmadan yalnızca tarayıcıda kullanım için [Tarayıcı uzantısı](extension.tr.md) sayfasına bakın.

## Burada nasıl çalışır

- **Hesap yok.** Kullanıcı profilleri, girişler veya bize ait sunucular yoktur.
- **Reklam ve izleme yok.** Banner, reklam ağı, kullanım istatistiği veya otomatik çökme raporu yoktur. Uygulamanın bağlantı kurduğu her adres [Gizlilik](../privacy.md) sayfasında listelenir.
- **Belge yok.** Hiçbir zaman pasaport, kimlik, telefon numarası, e-posta veya ödeme yöntemi istenmez.
- **Açık kod ve denetlenmiş dosyalar.** Kaynak kodu açıktır (bilgisayarda [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE), Android’de [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE)) ve SHA-256 sürüm sağlama toplamları bulunur.

## Herhangi bir ücretsiz VPN’de kontrol edilmesi gerekenler

- **Neden ücretsiz?** Her sunucunun bir masrafı vardır. Uygulamanın reklamlardan, tarama verisi satmaktan veya ücretli planlardan mı para kazandığına bakın. Proxy Workbench ücretli bir sunucu filosu işletmek yerine açık üçüncü taraf sunucu listelerini okur.
- **Uygulama izinleri.** Android’de **Workbench VPN** yalnızca VPN izni, yalnızca QR kodu için kamera izni ve kendi güncellemeleri için izin ister ([izin kılavuzu](android-permissions.tr.md)).
- **Temiz çıkış ve sahiplik.** [VPN’i temiz şekilde kapatıp kaldırmanıza](turn-off-vpn.tr.md) izin veren ve güvene ihtiyaç duyduğunuzda [kendi sunucunuza](own-server.tr.md) geçmenizi sağlayan açık kaynaklı araçları tercih edin.

## Reklam ve hesap olmadan neden ücretsiz?

Proxy Workbench, sizi açık üçüncü taraf sunucu ve proxy listeleri veya kendi anahtarınız üzerinden bağlayan açık kaynaklı bir programdır. İşlettiği bir abonelik, reklam ağı veya kullanıcı hesabı yoktur.

## Kayıt olmaması görünmez olduğum anlamına mı gelir?

Hayır. Ücretsiz bir sunucuyu kim işletiyorsa IP adresinizi ve açtığınız sitelerin adlarını hâlâ görür. Yabancıların sunucuları üzerinden asla parola girmeyin, çevrimiçi bankacılığı açmayın veya belge göndermeyin ([Ne kadar güvenli?](is-it-safe.tr.md)).

## Telefonda da hesap olmadan kullanabilir miyim?

Evet. Android 8 veya daha yenisinde **Workbench VPN** uygulamasını indirme sayfasından yükleyin ve profil oluşturmadan tek dokunuşla bağlanın ([Android kılavuzu](phone-android.tr.md)).

## İşe yaramadıysa

- **Sisteminiz imzasız bir indirme hakkında uyarıyor.** Açmadan önce indirme sayfasındaki SHA-256 değerini karşılaştırın ([ayrıntılar](../program/download-warnings.md#if-your-system-warns-about-a-download)).
- **Hiçbir ücretsiz sunucu yanıt vermedi.** **Yeniden deneyin** düğmesine basın, başka bir ülke deneyin veya [Çalışmıyor](it-does-not-work.tr.md) sayfasını okuyun.
- **Bankacılığa veya hesap girişlerine ihtiyacınız var.** Ücretsiz sunucular yabancılara aittir; bunun yerine [kendi sunucunuzu](own-server.tr.md) kullanın.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
