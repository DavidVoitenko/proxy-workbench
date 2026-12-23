---
layout: guide
lang: tr
title: "Ne kadar güvenli?"
description: "Hangi siteleri kimin görebildiğini, yabancı bir sunucu üzerinden neler yapabileceğinizi ve parola girdiyseniz ne yapmanız gerektiğini öğrenin."
entrance: both
order: 15.5
---

# Ne kadar güvenli?

[English](is-it-safe.md)

Yabancıların işlettiği bir sunucuyu siteler ve videolar için kullanabilirsiniz. Parola girmeyin, bankacılık işlemi yapmayın, iş veya belge paylaşmayın.

Ücretsiz sunucuları ve proxy'leri yabancılar işletir. Onları tanımıyoruz ve güvenilir olduklarını söyleyemeyiz. Uygulama, adreslerini internetteki açık listelerden alır. Birinin sunucusunu neden herkese açtığını kimse bilemez; proxy yanlışlıkla açık kalmış da olabilir.

## Kim neyi görebilir?

| Yöntem | Açtığınız siteleri kim görür? | Uygun olduğu işler | Uygun olmadığı işler |
| --- | --- | --- | --- |
| **Ücretsiz sunucu** | İşleten yabancı kişi. Adresinizi de görür. | Oturum açmadan girilen siteler ve videolar | Parolalar, banka, iş, belgeler, torrent |
| **Ücretsiz proxy** | Proxy'yi işleten yabancı kişi adresinizi de görür. İnternet sağlayıcınız da görür; proxy bağlantısı genellikle şifrelenmez. | Herkese açık sayfalar ve bir sitenin başka ülkeden nasıl göründüğünü kontrol etmek | Parolalar, banka, iş, belgeler, torrent |
| **Ücretli proxy veya VPN** | Satıcı adresinizi görür ve genellikle kimin ödeme yaptığını bilir. Proxy şifreleme kullanmıyorsa internet sağlayıcınız da görür. | Satıcıya güvenebileceğiniz her şey | Satıcıdan emin değilseniz banka işlemleri ve belgeler |
| [**Kendi sunucunuz**](own-server.tr.md) | Barındırma şirketi sunucu trafiğinin nereye gittiğini görür ve genellikle kimin ödeme yaptığını bilir. Yabancı kişiler kullanmaz. | Hesaplar, e-posta ve günlük işler. Banka, sunucu adresini reddedebilir. | Yabancılarla paylaşmak: yaptıkları her şey sizin yapmışsınız gibi görünür |
| **Sunucusuz** | Her zamanki gibi internet sağlayıcınız. | Banka dâhil normal internet kullanımı | Adresinizi gizlemek: siteler adresinizi görür |

Birinin sohbette veya kanalda herkesin kullanması için paylaştığı anahtar da ücretsiz sunucudur; sunucuyu bir yabancı işletir. Uygulama böyle bir anahtarla size ait anahtarı ayırt edemez ve size aitmiş gibi kullanır.

Ücretsiz WARP anahtarı farklıdır: sunucu sahibinin yerinde Cloudflare adlı şirket vardır; adresinizi o da görür.

Torrent kullanmamanızın nedeni şu: aynı dosyayı paylaşan herkes sunucunun adresini görür ve şikâyetler sunucu sahibine gider. Torrent programı bağlantıyı aşarak kendi adresinizi de gösterebilir.

## Sizi neler korur?

- **Site şifrelemesi: `https://`.** Sunucu sahibi site adını görür, ama okuduklarınızı ve yazdıklarınızı göremez. Tarayıcının **Güvenli değil** olarak işaretlediği bir sayfa okunabilir ve değiştirilebilir. Tarayıcı sertifikayla ilgili uyarı verirse sayfayı kapatın.
- **Sertifika kontrolleri.** Uygulama bağlanmadan önce sunucu üzerinden gerçek bir siteyi açar ve sertifikasını kontrol eder. Sertifikayı değiştiren sunucuyu kullanmaz.
- **Şifrelenmemiş sayfalar.** Uygulama, bulduğu ücretsiz sunucu ve proxy'ler üzerinden normal `http://` sayfalarını açmaz; sunucu sahibi bu sayfaları okuyup değiştirebilir. Telefonda bağlantıyı kesene kadar izin verebilirsiniz: **Daha fazla → Deneyimli kullanıcılar için → Şu anda korunanlar**. Kendiniz eklediğiniz bir anahtarla bu sayfalar açılır.
- **İki sunucu.** Bağlantı arka arkaya iki sunucudan geçebilir. İlk sunucu adresinizi görür ama siteleri görmez; ikincisi siteleri görür ama adresinizi görmez. Bağlantı yavaşlar. İkisi de aynı kişiye aitse veya ikinci sunucu şifreleme kullanmayan bir proxy ise bu yöntem işe yaramaz.

## Uygulama neleri yapamaz?

- Ücretsiz sunucuyu kimin işlettiğini ve neleri kaydettiğini söyleyemez. Kontrol, sunucunun çalıştığını gösterir; güvenilir olduğunu değil.
- Her siteyi kontrol edemez. Sunucu, kontrol edilmeyen bir sitenin taklidini yapabilir; bunu fark ederseniz yalnızca tarayıcı uyarır.
- Başka bir programa kopyaladığınız proxy'yi koruyamaz. Bu kontroller o programda çalışmaz.
- Oturum açtığınız bir siteden kimliğinizi gizleyemez.
- Dosyadaki virüslere veya sahte sitelere karşı koruma sağlayamaz.
- VPN kullandığınızı internet sağlayıcınızdan gizleyemez.

## Yabancıların sunucusunda bir şey girdiyseniz

1. Bağlantıyı kesin. Geri kalanını normal internetiniz üzerinden yapın. Site orada açılmazsa kendi sunucunuzu veya güvendiğiniz bir VPN'i kullanın.
2. O sitenin parolasını, aynı parolayı kullandığınız diğer yerlerdeki parolalarla birlikte değiştirin.
3. İki adımlı girişi açın: parola ve kod.
4. Hesap ayarlarından diğer tüm cihazlardaki oturumları kapatın.
5. Kart bilgisi mi girdiniz? Kartın üzerindeki numarayı arayıp bankanıza ulaşın.

Site adresi doğruysa ve tarayıcı **Güvenli değil** uyarısı vermediyse ya da sizi uyarmadıysa parolanızı muhtemelen kimse görmemiştir. Yine de değiştirmeniz iyi olur.

## Sizin sorumluluğunuzda olanlar

- **Yasalar.** VPN ve proxy kullanımıyla ilgili yasalar ülkeden ülkeye değişir. Yaşadığınız yerdeki kuralları öğrenin; uygulamayı nasıl kullandığınızdan siz sorumlusunuz.
- **Başkalarının sunucuları.** Bu sunucular üzerinden saldırı, istenmeyen ileti veya izinsiz erişim yapmayın; çok büyük dosyalar indirmeyin. Başkaları da sunucuları kullanıyor.
- **Garanti yoktur.** Uygulama ücretsizdir ve lisanslarında belirtildiği gibi garanti verilmeden sunulur: [bilgisayar için](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) ve [Android için](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE). Bu sayfa hukuki tavsiye değildir.

## Uygulamada nerede bulabilirsiniz?

- **Bilgisayarda:** **İnternet → Tüm yöntemler ve ayarlar → Ne kadar güvenli?** Aynı bağlantı, ücretsiz sunuculardan önceki soruda ve proxy listesinin altında da bulunur.
- **Android telefonda:** **Daha fazla → Yardım → Ne kadar güvenli?**

Yabancı sunucuları hiç kullanmak istemiyor musunuz? [Güvendiğiniz birinden proxy veya VPN alın](i-have-a-key.tr.md) ya da [kendi sunucunuzu kurun](own-server.tr.md). Uygulamanın kendisinin hangi adreslere bağlandığını [Gizlilik](../privacy.md) sayfasında bulabilirsiniz.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [proje ekibine yazın](https://github.com/DavidVoitenko/proxy-workbench/discussions).
