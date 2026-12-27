---
layout: guide
lang: tr
title: "Kayıt, reklam veya kimlik olmadan VPN"
description: "Proxy Workbench hesap istemez, reklam göstermez; pasaport, e-posta veya telefon istemez. Herhangi bir ücretsiz VPN’de kontrol etmeniz gerekenler."
entrance: open
order: 4.2
---

# Kayıt, reklam veya kimlik olmadan VPN

[English](no-account-no-ads.md)

Proxy Workbench ve **Workbench VPN** kayıt istemez, reklam göstermez; belge, e-posta, telefon numarası, banka kartı veya yaş doğrulaması istemez. Uygulamayı indirin, açın ve **Bağlan** düğmesine basın.

**İhtiyacınız olan düğme: Bağlan**

## Burada nasıl çalışır

- **Hesap yok.** Kullanıcı profilleri, girişler veya bize ait sunucular yoktur.
- **Reklam ve izleme yok.** Banner, reklam ağı, kullanım istatistiği veya otomatik çökme raporu yoktur. Uygulamanın bağlantı kurduğu her adres [Gizlilik](../privacy.md) sayfasında listelenir.
- **Belge yok.** Hiçbir zaman pasaport, kimlik, telefon numarası, e-posta veya ödeme yöntemi istenmez.
- **Açık kod ve denetlenmiş dosyalar.** Program açık kaynaklıdır (bilgisayarda [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE), Android’de [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE)). Sürüm dosyalarında SHA-256 sağlama toplamları bulunur ([İndirme nasıl kontrol edilir](../program/download-warnings.md#if-your-system-warns-about-a-download)).

## Herhangi bir ücretsiz VPN’de kontrol edilmesi gerekenler

1. **Neden ücretsiz?** Bir sunucu para tutar. Uygulamanın reklamlardan, tarama verisi satmaktan veya ücretli planlardan mı kazandığına bakın. Proxy Workbench kendi ücretli sunucu filosunu işletmek yerine açık üçüncü taraf sunucu ve proxy listelerini kullanır.
2. **Hesap olmaması görünmez olduğunuz anlamına gelmez.** Ücretsiz bir sunucuyu kim işletiyorsa IP adresinizi ve açtığınız sitelerin adlarını görür. Yabancıların sunucuları üzerinden asla parola girmeyin, bankanızı açmayın veya belge göndermeyin ([Ne kadar güvenli?](is-it-safe.tr.md)).
3. **Uygulama izinleri.** Android’de **Workbench VPN** yalnızca VPN izni, QR kodu taradığınızda kamera izni ve kendi güncellemeleri için izin ister. Kişiler, konum, dosyalar veya mesajlar için izin istemez ([Android kılavuzu](phone-android.tr.md)).
4. **Açık kod ve temiz çıkış.** Kaynak kodu incelenebilen, [VPN’i temiz şekilde kapatıp kaldırmaya](turn-off-vpn.tr.md) izin veren ve güvene ihtiyaç duyduğunuzda [kendi sunucunuza](own-server.tr.md) geçmenizi sağlayan araçları tercih edin.

## Nereden başlamalı

- **Bilgisayar:** [Engelli siteleri tek düğmeyle açın](connect.tr.md).
- **Android telefon veya tablet:** [Engelli siteleri Android telefonda açın](phone-android.tr.md) veya [Tablet için VPN](tablet.tr.md).
- **iPhone veya iPad:** [iPhone’da bilgisayarsız ücretsiz VPN](iphone-without-computer.tr.md).

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
