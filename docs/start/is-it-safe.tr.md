---
layout: guide
lang: tr
title: "Ne kadar güvenli?"
description: "Açtığınız siteleri kimin görebildiğini, tanımadığınız birinin işlettiği sunucu üzerinden neler yapmanın uygun olduğunu ve parola girdiyseniz ne yapmanız gerektiğini öğrenin."
entrance: open
order: 4
---

# Ne kadar güvenli?

[English](is-it-safe.md)

Tanımadığınız kişilerin işlettiği bir sunucu siteler ve videolar için uygundur. Parolalar, bankacılık, iş veya belgeler için kullanmayın.

Ücretsiz sunucuları ve proxy'leri tanımadığınız kişiler işletir. Onları tanımıyoruz ve güvenilir olduklarını söyleyemeyiz. Uygulama, adreslerini internetteki açık listelerden alır. Birinin sunucusunu neden herkese açtığını kimse bilemez; proxy yanlışlıkla açık kalmış da olabilir.

## Kim neyi görebilir?

<!-- who-sees -->

| Yöntem | Açtığınız siteleri kim görür? | Uygun olduğu işler | Uygun olmadığı işler |
| --- | --- | --- | --- |
| **Ücretsiz sunucu** | İşleten tanımadığınız kişi. Adresinizi de görür. | Oturum açmadan girilen siteler ve videolar | Parolalar, banka, iş, belgeler, torrentler |
| **Ücretsiz proxy** | Proxy'yi işleten tanımadığınız kişi adresinizi de görür. İnternet sağlayıcınız da görür; proxy bağlantısı genellikle şifrelenmez. | Herkese açık sayfalar ve bir sitenin başka ülkeden nasıl göründüğünü kontrol etmek | Parolalar, banka, iş, belgeler, torrentler |
| **Ücretli proxy veya VPN** | Satıcı adresinizi görür ve genellikle kimin ödeme yaptığını bilir. Proxy şifreleme kullanmıyorsa internet sağlayıcınız da görür. | Satıcıya güvenebileceğiniz her şey | Satıcıdan emin değilseniz banka işlemleri ve belgeler |
| [**Kendi sunucunuz**](own-server.tr.md) | Barındırma şirketi sunucu trafiğinin nereye gittiğini görür ve genellikle kimin ödeme yaptığını bilir. Tanımadığınız kişiler yoktur. | Hesaplar, e-posta ve günlük işler. Banka, sunucu adresini reddedebilir. | Tanımadığınız kişilerle paylaşmak: yaptıkları her şey siz yapmışsınız gibi görünür |
| **Sunucusuz** | Her zamanki gibi internet sağlayıcınız. | Banka dâhil normal internet kullanımı | Adresinizi gizlemek: siteler adresinizi görür |

Birinin sohbette veya kanalda herkesin kullanması için paylaştığı anahtar da ücretsiz sunucudur: sunucuyu tanımadığınız biri işletir. Uygulama böyle bir anahtarla size ait anahtarı ayırt edemez ve size aitmiş gibi kullanır.

Ücretsiz WARP anahtarı farklıdır: sunucu sahibinin yerinde Cloudflare adlı şirket vardır; adresinizi o da görür.

Torrent kullanmamanızın nedeni şu: aynı dosyayı paylaşan herkes sunucunun adresini görür ve şikâyetler sunucu sahibine gider. Torrent programı bağlantıyı aşarak kendi adresinizi de gösterebilir.

## Sizi neler korur?

- **Site şifrelemesi: `https://`.** Sunucu sahibi site adını görür, ama okuduklarınızı ve yazdıklarınızı göremez. Tarayıcının **Güvenli değil** olarak işaretlediği bir sayfa okunabilir ve değiştirilebilir. Tarayıcı sertifikayla ilgili uyarı verirse sayfayı kapatın.
- **Sertifika kontrolleri.** Uygulama bağlanmadan önce sunucu üzerinden gerçek bir siteyi açar ve sertifikasını kontrol eder. Sertifikayı değiştiren sunucuyu kullanmaz.
- **Şifrelenmemiş sayfalar.** Uygulama, bulduğu ücretsiz sunucu ve proxy'ler üzerinden normal `http://` sayfalarını açmaz; sunucu sahibi bu sayfaları okuyup değiştirebilir. Telefonda bağlantıyı kesene kadar izin verebilirsiniz: **Daha fazla → Deneyimli kullanıcılar için → Şu an neler korunuyor**. Kendiniz eklediğiniz bir anahtarla bu sayfalar açılır.
- **İki sunucu.** Bağlantı arka arkaya iki sunucudan geçebilir. İlk sunucu adresinizi görür ama siteleri görmez; ikincisi siteleri görür ama adresinizi görmez. Bağlantı yavaşlar. İkisi de aynı kişiye aitse veya ikinci sunucu şifreleme kullanmayan bir proxy ise bu yöntem işe yaramaz. **Mühürlü** seçeneği de vardır: bilgisayarda **Tüm yöntemler ve ayarlar → Koruma: normal, kilitli veya çift**, Android'de **Daha fazla → Koruma** bölümündedir. Arkasında Cloudflare WARP bulunan bir sunucu kullanır. Böylece sunucu sahibi sitelerinizi, Cloudflare ise adresinizi göremez. [Daha fazla bilgi](../vpn/double-protection.md)

## Uygulama neleri yapamaz?

- Ücretsiz sunucuyu kimin işlettiğini ve neleri kaydettiğini söyleyemez. Kontrol, sunucunun çalıştığını gösterir; güvenilir olduğunu değil.
- Her siteyi kontrol edemez. Sunucu, kontrol edilmeyen bir sitenin taklidini yapabilir; bu durumda yalnızca tarayıcı uyarır.
- Başka bir programa kopyaladığınız proxy'yi koruyamaz. Bu kontroller o programda çalışmaz.
- Oturum açtığınız bir siteden kimliğinizi gizleyemez.
- Dosyadaki virüslere veya sahte sitelere karşı koruma sağlayamaz.
- VPN kullandığınızı internet sağlayıcınızdan gizleyemez.

## Tanımadığınız birinin sunucusunda bir şey girdiyseniz

1. Bağlantıyı kesin. Geri kalanını normal internetiniz üzerinden yapın. Site orada açılmazsa kendi sunucunuzu veya güvendiğiniz bir VPN'i kullanın.
2. O sitenin parolasını, aynı parolayı kullandığınız diğer yerlerdeki parolalarla birlikte değiştirin.
3. İki adımlı girişi açın: parola ve kod.
4. Hesap ayarlarından diğer tüm cihazlardaki oturumları kapatın.
5. Kart bilgisi mi girdiniz? Kartın üzerindeki numarayı arayıp bankanıza ulaşın.

Site adresi doğruysa ve tarayıcı onu **Güvenli değil** olarak işaretlemediyse ya da uyarı vermediyse parolanızı muhtemelen kimse görmemiştir. Yine de değiştirmeniz iyi olur.

## Sizin sorumluluğunuzda olanlar

- **Yasalar.** VPN ve proxy kullanımıyla ilgili yasalar ülkeden ülkeye değişir. Yaşadığınız yerdeki kuralları öğrenin; uygulamayı nasıl kullandığınızdan siz sorumlusunuz ([Yaşadığınız yerde VPN yasal mı?](is-vpn-legal.tr.md)).
- **İş yerinde.** Ticari ve kurum içi kullanım lisanslarımız kapsamında serbesttir; önce BT yöneticinize sorun ([İş yerinde kullanabilir miyim?](use-at-work.tr.md)).
- **Hesap ve reklam yok.** Uygulama kayıt, reklam veya belge istemez ([Kayıt, reklam veya kimlik olmadan VPN](no-account-no-ads.tr.md)).
- **Başkalarının sunucuları.** Bu sunucular üzerinden saldırı, spam veya izinsiz giriş yapmayın; çok büyük dosyalar indirmeyin. Bu sunucuları başkaları da kullanıyor.
- **Garanti yoktur.** Uygulama ücretsizdir ve lisanslarında belirtildiği gibi garanti verilmeden sunulur: [bilgisayar için](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) ve [Android için](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE). Bu sayfa hukuki tavsiye değildir. [Kullanım koşulları](../terms.md)

## Uygulamada nerede bulabilirsiniz?

- **Bilgisayarda:** **İnternet → Tüm yöntemler ve ayarlar → Ne kadar güvenli?** Aynı bağlantı, ücretsiz sunuculardan önceki soruda ve proxy listesinin altında da bulunur.
- **Android telefonda:** **Daha fazla → Yardım → Ne kadar güvenli?**

## Telefonunuzda VPN kullanmak sizi riske atıyorsa

Android'de **Daha fazla → Dikkat çekmeyen bir uygulama** bölümünü açın:

- **Ana ekran simgesi ve adı.** Ana ekran ve Android TV için Hesap Makinesi, Notlar, Hava Durumu veya Saat'i seçin. Bildirimler nötr görünür ve kilit ekranında gizli kalır. Hızlı ayarlar düğmesi ve ana ekran widget'ı da nötr görünür; isterseniz bunları kaldırabilirsiniz. Android, Android ayarlarında gerçek adı, bağlıyken durum çubuğunda VPN simgesini ve Android'in zorunlu tuttuğu sistem bildirimini yine gösterir.
- **Uygulama kilidi.** Uygulama açılırken hemen ya da arka planda 1 veya 5 dakika kaldıktan sonra telefonunuzun parmak izini, yüz tanımasını, PIN'ini veya desenini isteyin. Sayfalar son uygulamalar listesinde hiç görünmez. Bağlantı, hızlı ayarlar düğmesi ve bildirim düğmeleri çalışmaya devam eder; böylece bağlantıyı kapatmanız hiçbir zaman engellenmez.
- **Her şeyi sil.** Bir kez onaylayınca telefondaki kayıtlı tüm bağlantıları, ayarları, listeleri ve raporları siler, ardından uygulamayı yeni yüklenmiş gibi kapatır.

Ne aradığınızdan emin değil misiniz? [Proxy, VPN, Tor veya DNS](vpn-proxy-tor-dns.tr.md). Bir VPN’den kurtulmak mı istiyorsunuz? [Kapatın veya kaldırın](turn-off-vpn.tr.md) ve [ödemeyi iptal edin](cancel-vpn-subscription.tr.md).

Başkalarının sunucusunu hiç kullanmamayı mı tercih edersiniz? [Güvendiğiniz birinden proxy veya VPN alın](i-have-a-key.tr.md) ya da [kendi sunucunuzu kurun](own-server.tr.md). Uygulamanın kendisinin hangi adreslere bağlandığını [Gizlilik](../privacy.md) sayfasında bulabilirsiniz.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
