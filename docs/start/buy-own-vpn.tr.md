---
layout: guide
lang: tr
title: "Güvenli, size ait VPN: neyi ve nereden almalısınız?"
description: "Hangi sunucuyu seçmeli, ücreti ne kadar, nasıl ödemeli ve sonra ne yapmalısınız? Satıcı fiyatları tarih ve bağlantılarla birlikte."
entrance: expert
order: 29
---

# Güvenli, size ait VPN: neyi ve nereden almalısınız?

[English](buy-own-vpn.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **3.3.3'ten daha yeni bir sürüm gerekir.** Sürüm numarası uygulama sayfasının altındadır. [Sürüm listesinde](https://github.com/DavidVoitenko/proxy-workbench/releases) daha yeni bir sürüm yoksa bu düğmeler henüz uygulamada bulunmuyor.
<!-- {% endcomment %} -->

Küçük bir sunucu kiralayın; Proxy Workbench onu yalnızca sizin kullanacağınız bir VPN'e dönüştürür. Kira ayda yaklaşık 2–7 dolar veya avrodur; uygulama ücretsizdir. Bilgisayarınızda terminal kullanmanız gerekmez. Barındırma sitesindeki sunucu konsoluna hazır bir ya da iki komut yapıştırmanız gerekebilir.

**Aradığınız düğme: Kendi güvenli VPN'iniz**. **Araçlar** sayfasında ve **İnternet → Tüm yöntemler ve ayarlar** bölümünde bulunur.

## Size gerekli mi?

| | Ücretsiz sunucular | Kendi sunucunuz | Hazır ücretli VPN |
| --- | --- | --- | --- |
| Ücret | 0 | ayda yaklaşık 2–7 $ veya 2–7 € | satıcıya bakın |
| Kurulum | tek düğme | barındırma şirketinden sipariş ve uygulamada üç adım | genellikle kendi uygulaması ve hesap |
| Açtığınız siteleri kim görür? | sunucu sahibi, bir yabancı | barındırma şirketi sunucunun bağlandığı adresleri görebilir | şirket; neleri kaydettiğini kendi açıklamalarından öğrenirsiniz |
| Adresi başkaları da kullanıyor mu? | herkes | yalnızca siz ve anahtarı verdiğiniz kişiler | diğer müşteriler |
| Kaç ülke var? | çok, ama her zaman değil | her sunucu için bir ülke | genellikle çok |
| Ne olabilir? | sunucu her an kapanabilir | adres engellenir, yenisini almanız gerekir | siteler ortak adresi tanıyıp bağlantıyı reddeder |

Henüz emin değil misiniz? Ücretsiz **Bağlan** düğmesiyle başlayın. Ücretsiz sunucularda parola girmeyin, bankacılık veya iş işlemi yapmayın. Bunlar için kendi sunucunuz ya da güvendiğiniz bir şirket gerekir.

Kendi sunucunuz sizi görünmez yapmaz. Barındırma şirketi kimin ödeme yaptığını bilir. Oturum açtığınız site de kim olduğunuzu bilir. Adres hep aynı ve yalnızca size ait olduğundan siteler sizi bu adresten tanıyabilir.

## Ne almalısınız?

Buna VPS, yani “sanal sunucu” denir. Sipariş verirken şunları seçin:

- **Bellek:** 1 GB yeterlidir, 512 MB da iş görür. Daha fazlası için ödeme yapmanıza gerek yok.
- **Sistem:** sade Ubuntu veya Debian. Hazır programların yüklü olduğu bir imajı (WordPress, LEMP, Plesk) seçmeyin; içindeki web sunucusu VPN'in kullanması gereken bağlantı noktasını tutar. Amazon Lightsail'de **OS Only** sekmesini seçin.
- **Adres:** kendine ait bir IPv4 adresi. En ucuz paketlerde bazen yalnızca IPv6 bulunur; bunlar uygun değildir.
- **Trafik:** tek kişi için ayda 500 GB genellikle yeterlidir. HD video saatte birkaç GB kullanır. Bazı satıcılar sunucunun aldığı ve gönderdiği verileri birlikte sayar; böylece 1 TB'ın yarısı size kalır. Limiti aşınca ne olduğunu öğrenin: bazıları sunucuyu yavaşlatır, bazıları ücret alır. Amazon Lightsail'de fazladan her GB en az 0,09 $ tutar; fazladan 100 GB, sunucunun kendisinden pahalıdır.
- **Süre:** saatlik veya bir aylık ödeme. Bir yıllık ücreti peşin ödemeyin.
- **SSH anahtarı:** uygulamadaki satırı yapıştırın. Satır, **Sunucu için anahtar oluşturun** düğmesiyle hazırlanır.

Kontrol paneli, yedekleme, lisans veya ikinci bir adrese ihtiyacınız yok.

## Hangi ülke?

- **Yakın olan daha hızlıdır.** Genellikle komşu ülke başka bir kıtadan daha iyi olur.
- **İhtiyacınız olan siteler o ülkede açılmalı.** Yapay zekâ ve video hizmetleri her ülkede çalışmaz.
- **Ülkenizi gizlemek mi istiyorsunuz?** Başka bir ülkede sunucu seçin.
- **Yasalar değişir.** Yaşadığınız yerde ve sunucunun bulunduğu ülkede nelere izin verildiğini öğrenin. Sunucunuz üzerinden yapılanlardan siz sorumlusunuz.

Bazı siteler, bazen bankalar da sunucu yalnızca size ait olsa bile veri merkezi adreslerini tanıyıp reddeder. Bu nedenle önce bir saatlik veya bir aylık sunucu kiralayın ve ihtiyacınız olan siteleri açın.

## Nasıl ödeme yapılır, neler istenir?

- Çoğu satıcı kart ve PayPal kabul eder. Hepsi kripto para kabul etmez.
- Banka kartınız yurt dışında reddedilebilir. Bilgilerinizi girmeden önce öğrenin: satıcının sitesinde ödeme yöntemleri yazar.
- Sanal ve ön ödemeli kartlar bazen kabul edilmez.
- Yeni müşteriden telefon numarasını doğrulaması veya belge göstermesi istenebilir. Gerçek bilgilerinizi verin; başka birinin bilgileriyle ya da uydurma bilgilerle verilen sipariş iptal edilebilir.
- Sipariş verirken VPN'i ve proxy'yi kapatın. Bazı satıcılar bunu ister.

## Ucuza nasıl deneyebilirsiniz?

1. Saatlik ödemeyi seçin. Bir akşamlık sunucu birkaç sente mal olur.
2. Kurup ihtiyacınız olan siteleri açın.
3. Uygun olmadı mı? Barındırma şirketinin sitesinde **Sil** düğmesiyle sunucuyu silin. Sunucuyu yalnızca kapatırsanız ücreti alınmaya devam eder.

Saatlik ödeme yok mu? Para iadesi yapıp yapmadıklarını okuyun ve bir aylık alın.

## Sunucu satıcıları

**Bu tanıtımdan para kazanmıyoruz ve özellikle kimseyi önermiyoruz.** Bağlantılar normal bağlantılardır, bize gelir getirmez. Satıcılar alfabetik sıradadır.

Tabloda, kontrol günü aşağıdaki koşulların tümünü karşılayan tanınmış satıcılar var:

- fiyat kendi sitelerinde hesapsız görülebiliyor;
- vergi öncesinde ayda en fazla 7 $ veya 7 € olan, en az 512 MB belleğe, Ubuntu ya da Debian'a ve kendine ait IPv4'e sahip paket var;
- belirtilen tutar, bir yıllık taahhüt olmadan bir aylık ücret;
- ödeme yöntemleri sitelerinde yazıyor.

Listede olmaması, satıcının kötü olduğu anlamına gelmez. Siteleri inceledik; bu satıcılardan alışveriş yapmadık.

<!-- sellers: day -->

Satıcıların sitelerindeki fiyat ve kuralları 23 Aralık 2026'da inceledik. Sonradan değişmiş olabilir; ödeme yapmadan önce satıcının sayfasına bakın.

<!-- /sellers: day -->

<!-- sellers: servers -->

| Satıcı | Uygun en ucuz paket | Ülkeler | Ödeme yöntemleri | İstedikleri | Deneme koşulları |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu), ABD [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 GB: 1 GB bellek, 1 TB trafik. Ayda **5 $**, saatte 0,0075 $ | ABD, Kanada, Avrupa'da 7 ülke, Hindistan, Endonezya, Japonya, Singapur, Avustralya, Brezilya | Kart, PayPal, Google Pay | Telefon numarası; SMS ile kod gönderilir | Saatlik ödeme. Hesapta kalan tutar istek üzerine iade edilir: ilk 7 gün içinde hesabı kapatırsanız tamamı, sonrasında 5 $ düşülerek |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/), ABD [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux, 512 MB: 512 MB bellek, toplam giriş ve çıkış 1 TB trafik. Ayda **5 $**, saatte 0,0067 $. 3,50 $'lık pakette IPv4 yok, uygun değil | ABD, Kanada, Avrupa'da 6 ülke, Asya ve Avustralya'da 8 yer, Brezilya | Kredi kartlarının çoğu | Kod gönderilen telefon numarası, adres, ödeme yöntemi | Saatlik ödeme. AWS yeni müşterilere 200 $'a kadar kredi vaat ediyor |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/), Almanya [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4: 8 GB bellek, sabit trafik limiti yok, “adil kullanım”. Ayda **6,40 €**. Bir aylık ödeme yaparken ayrıca tek seferlik 2 €; vergi ülkenize bağlı | Avrupa, Amerika, Asya, Avustralya | Kart, PayPal. Avro ile banka havalesi ve Skrill de kabul edilir. Kripto para kabul edilmez | İncelediğimiz sayfalarda bilgi yok | Bireysel müşteri ilk 14 gün içinde cayabilir |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets), ABD [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB: 512 MB bellek, 500 GB trafik. Ayda **4 $**, saatte 0,00595 $ | ABD, Kanada, Hollanda, Almanya, Birleşik Krallık, Hindistan, Singapur, Avustralya | Kart, PayPal, Google Pay, Apple Pay, Alipay; sabit kripto paralar herkese açık değil. Sanal ve ön ödemeli kart kabul edilmez | Ödeme yöntemi. PayPal'da 5 $'lık doğrulama ödemesi | Saniye hesabıyla ücret. İade yok |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/), Almanya [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02: 1 GB bellek, 20 TB trafik; Singapur'da 500 GB. Ayda **5,49 €**, saatte 0,0088 €. Finlandiya'da IPv4 dâhil, vergi hariç. Almanya'da 6,49 €, Singapur'da 7,99 €. Cost-Optimized serisinin paketleri o gün “kullanılamıyor” olarak işaretlenmişti | Almanya, Finlandiya, Singapur; ABD daha pahalı | Kart, PayPal, SEPA otomatik ödeme, banka havalesi. Apple Pay ve kripto para yok | Pasaport veya kimlik isteyebilir ya da kendi kartınızla ön ödeme isteyebilir. VPN kapalıyken kayıt olmanızı istiyor | Saatlik ödeme |
| [IONOS](https://www.ionos.com/servers/vps-usa), Almanya [2](https://www.ionos.com/servers/vps) | VPS S+: 2 GB bellek, sınırsız trafik. Ayda **6 $**. ABD sitesi için; vergi eklenebilir | ABD, Birleşik Krallık, Almanya, İspanya | Visa, Mastercard, American Express, Discover, PayPal (ABD sitesi) | İncelediğimiz sayfalarda bilgi yok | 30 gün içinde para iadesi. İstediğiniz zaman iptal edebilirsiniz |
| [Kamatera](https://www.kamatera.com/pricing/), ABD ve İsrail [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 GB: 1 GB bellek, 5 TB trafik. Ayda **4 $** | ABD, Kanada, Avrupa'da 7 ülke, İsrail, Hong Kong, Japonya, Singapur, Avustralya | Kart sahibinin adı yazılı kart. İlk kart ödemesinden sonra PayPal | Banka doğrulamalı kart (3-D Secure). Bu yoksa 10 $ depozito | Tek sunucu için 30 gün ücretsiz, 1 TB'a kadar trafik; kart gerekir. Süre dolmadan **Sil** düğmesiyle sunucuyu silin, yoksa ödeme otomatik başlar. İçinde bulunulan ay iade edilmez |
| [LunaNode](https://www.lunanode.com/pricing), Kanada [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s: 1 GB bellek, 1 TB trafik. Ayda **3,50 $**, saatte 0,00486 $ | Kanada (Toronto) | Kart, PayPal, Bitcoin | VPN veya proxy kapalıyken kayıt olmanızı istiyor. Kişisel VPN'e izin veriliyor, herkese açık olana verilmiyor | Saatlik ödeme, peşin. Kalan tutar istek üzerine iade edilir |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/), Fransa [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1: 4 GB bellek, sınırsız trafik; Asya'da 500 GB. Ayda **4,49 €**. İrlanda için aylık ödemede vergi hariç. Sayfadaki 3,81 €, 12 ay taahhüt verenlerin fiyatı (6. bağlantı herkese açık fiyat listesidir). O gün bu paket stokta yoktu | Avrupa, ABD, Hindistan, Singapur, Avustralya | Kart, PayPal | Siparişi elle kontrol edip belge isteyebilir | Bireysel müşteri ilk 14 gün içinde cayabilir; kullanılan günlerin ücreti kesilir |
| [Vultr](https://www.vultr.com/pricing/), ABD [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 GB: 1 GB bellek, 1 TB trafik. Ayda **5 $**, saatte 0,007 $. IPv4'lü 512 MB paket 3,50 $ ve yalnızca New York yakınında. 2,50 $'lık pakette IPv4 yok. Rakamlar herkese açık paket listesinden (2. bağlantı); fiyat sayfası bizde açılmadı | Altı kıtada 31 şehir | Kart, PayPal, Alipay, UnionPay, BitPay üzerinden kripto para | E-posta adresi ve ödeme yöntemi | Saatlik ödeme. İade yok |
| [Webdock](https://webdock.io/en/pricing), Danimarka [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential: 2 GB bellek, dışarı giden trafik 1 TB. Ayda **2,15 €** | Danimarka | Kart, PayPal | İncelediğimiz sayfalarda bilgi yok | En kısa süre bir ay. İade yok |

<!-- /sellers: servers -->

Satıcı adlarının yanındaki numaralar, bilgileri okuduğumuz diğer sayfalara götürür.

**Kullanıcı adı.** Uygulama bunu sorar. Satıcıların sitelerinde şu bilgiler var:

<!-- sellers: logins -->

- Amazon Lightsail: `ubuntu` veya `admin` (Debian)
- Contabo: `root`
- DigitalOcean: `root`
- Hetzner: `root`. Sitedeki konsol parola ister; **Rescue → Reset Root Password** seçeneği parola verir
- LunaNode: `ubuntu` veya `debian`
- OVHcloud: `ubuntu` veya `debian`
- Vultr: `root`
- Webdock: boş sunucuda kullanıcıyı panelden kendiniz oluşturun (**Shell Users**): anahtarı ekleyip **Passwordless Sudo**'yu açın. `admin` yalnızca web sunucusu yüklü imajlarda kullanılır; bunlar uygun değildir

<!-- /sellers: logins -->

Diğer satıcılar için sunucu hakkındaki e-postaya bakın. Genellikle kullanıcı adı `root` olur.

## Güvenilmez satıcı işaretleri

- Fiyatı tablodaki herkesinkinden çok düşük ya da “tek ödemeyle ömür boyu” diyorlar.
- Sitede şirket adı, adres veya para iadesi koşulları yok.
- Yalnızca kripto para ya da bireysel kişiye havale istiyorlar.
- “Tam anonimlik”, “her şey serbest” veya “asla engellenmez” diye vaat veriyorlar.
- Boş sunucu yerine hazır anahtar ya da “kurulmuş VPN sunucusu” satıyorlar; satıcı erişimi elinde tutar.
- E-posta parolanızı veya anahtar dosyanızı istiyorlar. Gerçek barındırma şirketi yalnızca `ssh-ed25519` ile başlayan satırı ister.

## Satın aldıktan sonra: üç adım

1. **Satın alın.** Uygulamada **Tüm yöntemler ve ayarlar → Kendi güvenli VPN'iniz** bölümünü açıp **Sunucu için anahtar oluşturun**'a basın. Satırın tamamını siparişteki “SSH key” alanına kopyalayın. Sunucu zaten hazırsa veya böyle bir alan yoksa komutu kopyalayıp barındırma sitesindeki sunucu konsoluna yapıştırın.
2. **Adresi yapıştırın.** Adres `203.0.113.5` biçimindedir; barındırma panelinde veya e-postada bulabilirsiniz. Kullanıcı adını kontrol edin.
3. **Kurun.** Uygulama sunucuda nelerin değişeceğini ve sunucu parmak izini gösterir. Parmak izini barındırma sitesindekiyle karşılaştırın. Sitede görünmüyor mu? Yanında, sunucu konsolunda gösteren bir komut bulunur. Aynı mı? **Sunucuyu ayarla**'ya, ardından **Bağlan**'a basın.

Telefon için: kurulumdan sonra **Kodu telefona gösterin** düğmesine basıp telefonu koda doğrultun. Ayrıntılar: [Android](phone-android.tr.md), [iPhone](phone-iphone.tr.md).

## Çalışmadıysa

- **“Sunucu uygulamanın erişimine izin vermedi.”** Kullanıcı adını ve anahtarı kontrol edin. **Sunucu için anahtar oluşturun**'a yeniden basın; anahtar değişmez. Komutu sunucu konsoluna yapıştırın. Uygulamadaki kullanıcı adı, konsolda oturum açarken kullandığınız ad olmalı.
- **Konsol parola istiyor.** Parolayı barındırma panelinde veya sunucu hakkındaki e-postada bulabilirsiniz; çoğu zaman panelden sıfırlamak da mümkündür. Konsola metin yapışmıyor mu? Komutu yazın.
- **“Sunucu kuruldu ancak buradan yanıt vermiyor.”** Barındırma sitesinin kendi güvenlik duvarı olabilir. Uygulamanın belirttiği bağlantı noktalarını açın. Amazon Lightsail, Ubuntu ve Debian'da başlangıçta yalnızca 22 ve 80 numaralı bağlantı noktalarını açar.
- **“Bu sunucu uygun değil”** ya da **“Sunucuda başka bir program, genellikle web sunucusu, VPN'in ihtiyaç duyduğu bir bağlantı noktasını kullanıyor.”** Barındırma panelinden sade Ubuntu veya Debian'ı yeniden yükleyin. Sunucudaki her şey silinir.
- **İhtiyacınız olan site açılmıyor.** Başka ülke veya satıcı deneyin. Yapay zekâ hizmetleri için [ayrı bir kontrol](ai-services.tr.md) var.
- **Artık sunucuya ihtiyacınız yok.** Ödeme sürmesin diye barındırma sitesinden sunucuyu silin.

Diğer sorular: [Kendi sunucunuzu kurun](own-server.tr.md).

## Güvende kalmak için

- **Sistemi ayda bir güncelleyin.** Uygulama bunu yapmaz. Sunucu konsoluna `sudo -i`, ardından `apt update && apt upgrade` yazın ve sunucuyu barındırma panelinden yeniden başlatın.
- **Barındırma şirketindeki hesabınızı koruyun.** Hesaba giren kişi sunucuyu da ele geçirir. Başka yerde kullanmadığınız bir parola belirleyip iki adımlı girişi açın.
- **Anahtar dosyasını veya sunucu parolasını kimseyle paylaşmayın.** Arkadaşınız için uygulamadaki kod ya da bağlantı yeterlidir. Arkadaşınızın sunucunuz üzerinden yaptıklarından siz sorumlu olursunuz.

## VPN değil proxy gerekiyorsa

Proxy, tek bir programın veya tarayıcı profilinin adresini değiştirir. Bilgisayarın yaptığı her şeyi şifrelemez. Satıcı, proxy üzerinden hangi siteleri açtığınızı görür. Kullanıcı adı ve parola isteyen proxy alın; bunlar yoksa adresi öğrenen herkes kullanabilir.

| Tür | Nedir? | Ne için kullanılır? | Makul ücret |
| --- | --- | --- | --- |
| Veri merkezi | sunucu adresi | Hızlı ve ucuz kullanım: fiyat kontrolü, betikler, sıkı koruması olmayan siteler | Size ait adres için ayda yaklaşık 0,5–2,5 $; paylaşılan yüz adres yaklaşık 3 $ |
| Ev (konut) | ev interneti adresi | Veri merkezlerini reddeden siteler | GB başına yaklaşık 1–8 $ |
| Mobil | mobil ağ adresi | En katı siteler; diğerleri için genellikle gereksiz | GB başına 2 $'dan başlayan fiyatlar veya adres için günde yaklaşık 10 $ |

Paylaşılan proxy'ler daha ucuzdur ama başkalarının kullanımı yüzünden site bunları engellemiş olabilir. Ev proxy'lerinde ücret GB üzerinden hesaplanır; video izlemek pahalıya gelir. Satıcıya ev adreslerinin nereden geldiğini ve sahiplerinin buna izin verip vermediğini sorun.

### Proxy satıcıları

Seçim ölçütü aynı: fiyat kendi sitesinde hesapsız görülüyor, ilk küçük sipariş için telefon görüşmesi veya sözleşme gerekmiyor ve ödeme yöntemleri sitede yazıyor. Yalnızca şirketlere satış yaptığını belirten satıcıları eklemedik. **Bu tanıtımdan para kazanmıyoruz ve özellikle kimseyi önermiyoruz.**

<!-- sellers: proxies -->

| Satıcı | Veri merkezi | Ev | Mobil | Ödeme yöntemleri | İstedikleri | Deneme koşulları |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | GB başına 0,50 $ | GB başına 1 $ | GB başına 2 $ | Kart, Google Pay, Apple Pay, Alipay; kimlik kontrolünden sonra kripto para | Kripto parayla ödemede belge | İlk sipariş 5 $, sonrakiler 50 $'dan başlar. İlk sipariş için 7 gün içinde iade vaat ediyor; kripto para iade edilmiyor |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | Ayda 3,50 $'a 100 paylaşılan adres | GB başına 4 $ | GB başına 8 $; o gün indirimle 4 $ | Kart, PayPal, Google Pay, Apple Pay, Alipay, kripto para (her tür için değil) | İncelediğimiz sayfalarda bilgi yok | 3 gün ve 100 MB ücretsiz, ancak sonrasında paket otomatik başlar. En fazla %20 kullanıldıysa 14 gün içinde iade |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 30 günlüğüne 9 $'a 5 size ait adres | GB başına 7,35 $ | Tek adres için günde 10,11 $ veya 30 günlüğüne 130 $ | Kart, PayPal, Google Pay, Apple Pay, Alipay, kripto para | PayPal kullanırken kimlik kanıtı | Ev proxy'leri çalışmıyorsa ve en fazla 100 MB kullanıldıysa 24 saat içinde iade; kripto para iade edilmiyor |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | Adres başına ayda 1 $ | GB başına 5 $ | GB başına 7,50 $ | Kart, PayPal, Google Pay, Apple Pay. Kripto para yok | Herkes form dolduruyor: şirket adı, iletişim bilgileri, kullanım amacı. Satıcı başvuruların en az dörtte birini reddettiğini yazıyor | En ucuz paket ayda 15 $, iade yok. Ücretsiz deneme yalnızca istek üzerine |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | Adres başına 0,49 $'dan başlar; siparişte süre belirtilir | GB başına 3,50 $ | Adres başına 10 $'dan başlar; siparişte süre belirtilir | Kart, PayPal, kripto para | İncelediğimiz sayfalarda bilgi yok | Çalışmıyorsa 24 saat içinde iade veya başka proxy |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | ABD adresi başına ayda 2,50 $, en az 5 adres | GB başına 3,50 $ | Ayda 250 $'dan başlar | Kart, PayPal. Kripto para yok | İncelediğimiz sayfalarda bilgi yok | Kartsız ücretsiz deneme. Veri merkezi proxy'si için 2 gün içinde iade |
| [Webshare](https://www.webshare.io/pricing) | Ayda 2,99 $'a 100 paylaşılan adres | GB başına 3,50 $ | Bulunamadı | Kart; telefonda Google Pay ve Apple Pay | İncelediğimiz sayfalarda bilgi yok | Kartsız, ayda 1 GB ve 10 paylaşılan adres ücretsiz. Az trafik kullanıldıysa 2 gün içinde iade |

<!-- /sellers: proxies -->

Tahmin yürütmedik: “bulunamadı”, incelediğimiz sayfalarda o fiyata rastlamadığımız anlamına gelir. Vergi eklenebilir.

### Büyük siparişten önce kontrol edin

1. En küçük ürünü alın: bir adres, bir GB veya bir gün.
2. Bilgisayarda **Kendi proxy’m var**'a basın; Android'de **Daha fazla → Kendi sunucum veya proxy** bölümünü açın. Satıcının verdiği satırı yapıştırın. Bilgisayarda **Denetleyin ve bağlanın**'a, Android'de **Denetle ve bağlan**'a basın.
3. [Hız ve adres temizliği](../vpn/speed-and-cleanliness.md) sayfasında ülkeyi, hızı ve adresin bulunduğu listeleri kontrol edin.
4. İhtiyacınız olan siteyi açın. Bir iki gün sorunsuz çalışıyor mu? O zaman daha fazlasını alın.

Çalışmıyor mu? Satıcıya hemen yazın; para iadesi için çoğu zaman yalnızca bir iki gününüz olur.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
