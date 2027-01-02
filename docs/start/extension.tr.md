---
layout: guide
lang: tr
title: "Tek düğmeli tarayıcı uzantısı"
description: "Chrome, Edge, Brave, Opera veya Firefox'a uzantıyı yükleyin. Yalnızca bu tarayıcıyı denetlenmiş ücretsiz proxy'ler, kendi proxy'niz veya yerel ağ geçidi üzerinden yönlendirin."
entrance: open
order: 12
---

# Tek düğmeli tarayıcı uzantısı

[English](extension.md)

Uzantı, bilgisayara hiçbir şey yüklenemeyen durumlar içindir. Yalnızca bu tarayıcının adresini değiştirir ve yönetici izni gerektirmez.

**Gereken düğme: Bağlan**

## Arşivi indirin

- Chrome, Edge, Brave ve Opera için: [proxy-workbench-extension-chrome.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-chrome.zip)
- Firefox 115 ESR dahil Firefox 109 ve sonraki sürümler için [proxy-workbench-extension-firefox.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-firefox.zip) dosyasını indirin.

Tarayıcı mağazalarında uzantı henüz yok, bu yüzden onu elle yükleyin. Python veya başka bir program gerekmez. İndirme başlamazsa aynı dosyaları [GitHub'dan](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension) alın.

## Chrome, Edge, Brave ve Opera'ya yükleyin

1. Arşivi, yerinde kalacak bir klasöre, örneğin Belgeler klasörünüze açın. Tarayıcı uzantıyı buradan okur, bu yüzden klasörü silmeyin veya taşımayın.
2. Uzantılar sayfasını açın: `chrome://extensions`, `edge://extensions`, `brave://extensions` veya `opera://extensions`.
3. **Geliştirici modu**'nu açın.
4. **Paketi açılmış öğe yükle**'ye tıklayın ve `manifest.json` dosyasının bulunduğu klasörü seçin.
5. Proxy Workbench'i araç çubuğuna sabitleyin.

Yeni sürüm kendiliğinden gelmez. Arşivi yeniden indirin, aynı klasördeki dosyaları değiştirin ve uzantı kartındaki yuvarlak oka tıklayın.

### Diğer masaüstü tarayıcılar

| Tarayıcı | Gerekenler |
| --- | --- |
| Edge | Chrome arşivi, `edge://extensions` adresinde geliştirici modu. |
| Opera | Chrome arşivi, `opera://extensions`. İhtiyacınız olan sitelere erişimi kontrol edin. Yerleşik VPN veya proxy araçları proxy denetimini engelleyebilir. |
| Brave | Chrome arşivi, `brave://extensions`. Proxy'yi hangi uzantının denetlediğini kontrol edin. |
| Yandex Browser | Klasörden yükleme varsa `browser://extensions` adresinde Chrome arşivini deneyin. |
| Vivaldi | Chrome arşivi, `vivaldi://extensions`. |
| Safari | Hiçbir arşiv uymaz. Safari için farklı ağ denetimi ve Apple imzası olan ayrı bir derleme gerekir. |

Chrome türevleri Manifest V3 ve proxy'yi denetleme izni ister. Parolayla oturum açmak için Chrome 108 veya `webRequestAuthProvider` destekleyen uyumlu bir tarayıcı gerekir. Tarayıcı ve yönetici korumaları bunu engelliyorsa bu korumaları kaldırmayın.

## Firefox'a yükleyin

Aynı arşiv Windows 7, 8 ve 8.1 ile eski Mac bilgisayarlarda Firefox 115 ESR’yi destekler. Firefox, uzantının istekleri yönlendirebilmesi için kurulum sırasında tüm sitelere erişim izni verir. Her site için ayrı ayrı erişim açmanız gerekmez. Siz **Bağlan** düğmesine tıklayana kadar proxy kapalı kalır.

1. Arşivi bir klasöre açın.
2. `about:debugging#/runtime/this-firefox` adresini açın.
3. **Geçici Eklenti Yükle**'ye tıklayın ve o klasördeki `manifest.json` dosyasını seçin.

Firefox bu şekilde yüklenen bir eklentiyi yalnızca tarayıcıyı kapatana kadar tutar. Her başlatmadan sonra `manifest.json` dosyasını yeniden yükleyin. Uzantı mağazaya girene kadar böyle devam eder.

Güncellemek için bağlantıyı kesin, aynı klasördeki dosyaları değiştirin ve `about:debugging#/runtime/this-firefox` sayfasındaki uzantı kartında **Yeniden yükle** düğmesine tıklayın. Ayarlarınızı ve site listelerinizi korumak için aynı tarayıcı profilini kullanın ve eklentiyi kurulu bırakın.

## Kullanımı

1. Uzantı simgesine tıklayın ve bir kaynak seçin:
   - **Ücretsiz ve denetlenmiş**: Bu proje için GitHub Actions tarafından üç saatte bir denetlenen HTTP ve SOCKS5 proxy'leri; yedek yansılar da kullanılır.
   - **Kendi proxy'niz**: Sunucu adresi, bağlantı noktası ve isteğe bağlı kullanıcı adı ile parola. Proxy oturum açma bilgisi istiyorsa **Proxy oturum açmaya izin ver**'e tıklayın.
   - **Ağ geçidi**: Bu bilgisayarda çalışan Proxy Workbench (varsayılan olarak `127.0.0.1:8899`).
2. Ücretsiz proxy'lerde **Ülke**'yi seçin (başlangıçta **En hızlısı** seçilidir) ve **Bağlan**'a tıklayın.
3. İlk ücretsiz proxy'den önce uzantı bir uyarı gösterir. Uyarıyı okuyun ve **Anladım, bağlan**'a tıklayın.
4. Uzantı adayları sırayla denetler, her adres için 6 saniye sınırla en fazla 12 adresi dener ve ilerlemeyi **Proxy denetleniyor: 3 / 12** biçiminde gösterir.
5. Rozette **ON** görünce sitenizi açın. İşiniz bitince **Bağlantıyı kes**'e tıklayın.

## Proxy üzerinden açılan siteler

**Tüm siteler** varsayılandır. Localhost, özel adresler ve **Proxy'yi atla** içindeki kayıtlar doğrudan gider. Alan adı kuralları alt alan adlarını da kapsar.

**Bir site, liste veya sekme seçtiğinizde diğer trafik bu proxy'nin koruması olmadan doğrudan gider.** Resimler ve videolar başka alan adları kullanabilir. Bağlantı denetimi yine proxy üzerinden yapılır. Chrome'da bu, tarayıcı sayfa yolunu gizlediği için `www.gstatic.com` adresine yapılan tüm HTTPS isteklerini kapsar.

1. Normal bir web sayfası açın ve uzantı simgesine tıklayın. Gösterilen alan adını her sekmede yönlendirmek için **Yalnızca bu site** seçeneğini seçin. Chrome'da `activeTab`, açılır pencereyi açtığınızda uzantının geçerli sayfa adresini okumasına izin verir.
2. Firefox'ta **Yalnızca bu sekme**, o sekmedeki gezinmeyi izler. Diğer sekmeler ve sekme kimliği olmayan istekler doğrudan gider.
3. Seçiminizi gözden geçirin, **Bağlan**'a tıklayın ve sayfayı yeniden yükleyin. Bağlanmadan önce seçimi iptal etmek için aynı seçime tekrar tıklayın. **Bağlantıyı kes**, önceki tarayıcı ayarlarını geri yükler. Seçili bir sekmeyi kapatmak da proxy'nin bağlantısını keser.
4. Kayıtlı bir liste için **Ayarlar → Yalnızca listedeki siteler** yolunu izleyin. **Video**, **Yapay zekâ**, **Sosyal medya** veya tekil hizmetleri seçin. Kendi alan adlarınızı her satıra bir tane olacak şekilde ekleyin ve **Kaydet**'e tıklayın. Değişiklikler bir sonraki bağlantıda etkin olur. Normal duruma dönmek için **Tüm siteler** seçeneğini seçin ve istisnaları gözden geçirin.

## Bir site veya sekme için ülke seçin

**Ücretsiz ve denetlenmiş** altında **Listeyi yenile**'ye tıklayın. **Ülke** menüsü adların yanında iki harfli kodları gösterir. Ülke bilgisi listenin son denetimindeki durumu yansıtır; çıkış adresi o zamandan beri değişmiş olabilir.

1. **Ayarlar → Siteye göre ülke** bölümünü açın. Bir alan adı, bir boşluk ve bir ülke kodu girin. Her satıra bir alan adı yazın; en fazla 20 alan adı ekleyebilirsiniz.
2. **Kaydet**'e tıklayın. Kurallar bir sonraki bağlantıda geçerli olur ve alt alan adlarını da kapsar. Daha ayrıntılı bir alt alan adı kuralı önceliklidir. **Proxy'yi atla** listesi ikisinden de önceliklidir.
3. **Yalnızca listedeki siteler** modunda ülke atanmış alan adları da proxy üzerinden geçer. **Yalnızca bu site** ve **Yalnızca bu sekme** ana ülke seçimini kullanır. Bir kuralı kaldırmak için satırını silip kaydedin.
4. Chrome ve Edge bir alan adı kuralını tüm sekmelere uygular. Firefox'ta **Tüm siteler** modunda bağlanın, bir sekme açın ve uzantı simgesine tıklayın. **Bu sekmenin ülkesi** seçeneğini seçin ve sayfayı yeniden yükleyin. İki ayrı sekmede aynı site için farklı ülkeler kullanabilirsiniz.

Firefox'ta rozet seçilen sekmenin ülke kodunu gösterir. O sekme kimliğine sahip istekler, herhangi bir site kuralından önce sekmenin ülkesini kullanır. İstisnalar geçerli kalır. Sekme kimliği olmayan istekler genel kuralları izler. Değişikliği geri almak için **Site ve tarayıcı ayarlarını kullan** seçeneğini seçin. Sekmeyi kapatmak veya bağlantıyı kesmek de seçimi temizler. Aynı anda en fazla 20 sekme için ülke ayarlayabilirsiniz.

Tarayıcı, bir site veya sekme için aynı ülkede en fazla dört adres alır. Bunlar çalışmazsa sayfa yüklenmeyebilir. Uzantı bu kural için doğrudan yol veya başka ülke önermez. Yeni sekme seçimi için adres yoksa uzantı sorunu bildirir ve önceki seçimi korur.

## Masaüstü ağ geçidini kullanın

HTTP ağ geçidi Proxy Workbench içinde zaten çalışıyorsa **Ağ geçidi** seçeneğini seçin, sunucu adresi ile bağlantı noktasını masaüstü uygulamasıyla karşılaştırın ve uzantıda **Bağlan**'a tıklayın. Uzantı uygulamayı aramaz veya başlatmaz. Çıkışı ağ geçidi ayarlarından değiştirin. Tarayıcı ayarlarınızı geri yüklemek için **Bağlantıyı kes**'e tıklayın.

## SwitchyOmega veya ZeroOmega'dan kuralları taşıyın

1. Eski uzantıda "Import/Export -> Make backup" seçeneğini seçin. Bu dosyayı gizli tutun.
2. Proxy Workbench'te **Ayarlar → Kuralları içe aktar** yolunu izleyin ve bir `.bak` dosyası (şema 2 JSON) ya da UTF-8 veya Base64 AutoProxy listesi seçin. Sınırlar 1 MiB, 256 profil ve mevcut liste dahil 4096 kuraldır.
3. Önerilen modu, proxy alan adlarını ve istisnaları inceleyin. Atlanan kayıtlar satır numaralarını veya `#2/3` gibi profil ve kural numaralarını gösterir. `*.example.org`, `||example.org^` ve `@@||example.org^` gibi basit alan adları ve istisnalar desteklenir. Farklı profillerdeki alan adlarının tümü seçili tek proxy'yi kullanır. Yollar, karmaşık desenler, sunucular, parolalar, abonelikler ve betikler içe aktarılmaz.
4. **Listeye ekle**'ye tıklayın, alanları gözden geçirin ve **Kaydet**'e tıklayın. Proxy alan adı eklemek **Yalnızca listedeki siteler** seçeneğini etkinleştirir. Mevcut kayıtlar yerinde kalır. Önizlemede **İptal**, her şeyi olduğu gibi bırakır. Kaydettikten sonra değişikliği geri almak için eklenen satırları silin ve eski modu geri seçin.

## Omega'da Workbench proxy'si kullanın

Önce Omega'yı yedekleyin. Masaüstü uygulamasında çalışan HTTP ağ geçidinizin adresini ve bağlantı noktasını kontrol edin. SwitchyOmega veya ZeroOmega'da bir "Proxy" profili oluşturun, HTTP, `127.0.0.1` ve o bağlantı noktasını girin, değişiklikleri uygulayın ve profili seçin. Proxy'yi yalnızca bir uzantı denetlemelidir.

ZeroOmega için "Geçit -> Geliştirici araçları -> ZeroOmega" altında bir [ağ geçidi profili indirebilirsiniz](../gateway/omega-profile.md#download-from-desktop). Mevcut ayarları korumayı seçin, değişiklikleri inceleyin ve yeni dosyayı "Import/Export -> Restore from file" ile yükleyin. Geri yüklemek mevcut ayarların yerini alır. Geri dönmek için ilk yedeği geri yükleyin ve önceki profili seçin.

## Chrome'da proxy parolaları

**Kendi proxy'niz** altında HTTP seçin ve sunucu adresi, bağlantı noktası, kullanıcı adı ve parolayı girin. **Proxy oturum açmaya izin ver**'e tıklayın. Tüm sitelere erişim izni, tarayıcının herhangi bir hedef için proxy oturum açma isteklerini uzantıya bildirmesini sağlar. Uzantı yalnızca seçili proxy sunucusuna ve bağlantı noktasına, her istekte bir kez yanıt verir. Reddedilirse bilgilerinizi kontrol edin. Chrome, SOCKS5 için bu oturum açma yöntemini desteklemez.

Tarayıcı profili bu bilgileri saklar. Parolayı masaüstü uygulamasında tutmak için parola gerektirmeyen özel yerel bağlantı noktalı **Ağ geçidi** özelliğini kullanın. Bu bağlantı noktasını diğer cihazlara kapalı tutun.

## Siteler ne görür

Tarayıcının saat dilimi ve dilleri için **Siteler ne görür** bölümünü açın. Uzantı bunları değiştirmez. **IP ve WebRTC’yi denetle**, `api64.ipify.org` adresine bağlanır. Hizmet, uzantı sayfası isteğinin IP adresini görür. Site, liste veya sekme modunda bu istek doğrudan gidebilir; bu nedenle seçili sayfa farklı bir adres gösterebilir.

WebRTC denetimi, harici bir sunucu olmadan yerel adresleri arar. Tarayıcı bir `.local` adı gösterebilir veya adresleri gizleyebilir. Boş sonuç koruma garantisi vermez. **Bağlantı sırasında WebRTC’yi sınırla**, tüm sekmeler için tarayıcı ayarını denetler. Uzantının kısıtlamasını kaldırmak için onay kutusunun işaretini kaldırın.

Firefox ayrıca **Bağlıyken WebRTC’yi kapat. Aramalar kesilebilir.** seçeneğini sunar. Bu ayar istisnalar dahil tüm sekmeleri etkiler. Başlangıçta işaretli değildir. Önceki ayarı geri yüklemek için işareti kaldırın veya bağlantıyı kesin. Chrome ve Edge, uzantının UDP üzerindeki WebRTC trafiğini sınırlamasına izin verir.

Tarayıcınızda WebRTC denetimi yoksa uzantı bu onay kutusunun yerine kısa bir açıklama gösterir.

## Bilmeniz gerekenler

- **Yalnızca bu tarayıcı.** Uzantı tüm bilgisayarın bağlantısını değiştirmez ve sistem VPN'i değildir. Diğer programlar doğrudan bağlanır.
- **Başkalarının sunucuları.** Ücretsiz proxy'ler başkalarına aittir. Sunucu sahibi hangi siteleri açtığınızı görebilir. Bu proxy'ler üzerinden parola girmeyin ve bankanızı açmayın.
- **Yalnızca HTTPS.** Ücretsiz proxy üzerinden yalnızca `https://` ve `wss://` adresleri geçer. Seçili sitelerdeki şifresiz `http://` sayfaları engellenir.
- **WebRTC.** Onay kutusu seçiliyse ve tarayıcı izin verirse uzantı `webRTCIPHandlingPolicy` değerini `disable_non_proxied_udp` yapar. Tarayıcı ilkesi bu ayarı engellerse WebRTC gerçek adresinizi gösterebilir.
- **Ülke etiketleri.** Ülke bilgileri `proxies/countries.json` dosyasından veya tekil adres etiketlerinden gelir. Tek başına ülke toplamları seçilen ülkedeki bir proxy'yi belirleyemez.
- **Yerel depolama.** Ayarlar ve kurallar tarayıcıda kalır. Listeler ve denetimler dış hizmetleri kullanır.

## Çalışmadıysa

- **Geliştirici modu açılamıyor.** Bu bilgisayarı yöneten kişi bunu yasakladı ve uzantı buraya yüklenemez.
- **Çalışan proxy bulunamadı.** Uzantı en fazla 12 adres denedi ve proxy'yi kapattı. Başka bir ülke deneyin, **Listeyi yenile**'ye tıklayın veya daha sonra yeniden deneyin.
- **Proxy listesi GitHub'dan veya yansılarından yüklenemedi.** Bu ağ GitHub'ı ve yansılarını engelliyor. **Kendi proxy'niz** veya **Ağ geçidi** seçeneğini kullanın.
- **Proxy kullanım sırasında çalışmayı durdurdu.** Uzantı yerine geçecek ücretsiz bir proxy arar. Rozet arama sırasında `...`, bağlıyken `ON`, ilk bağlantı başarısız olursa `X` gösterir. Yedeklerden hiçbiri çalışmazsa `STOP`, ana proxy için trafiğin duraklatıldığı anlamına gelir. Uzantı her dakika yeniden dener. Ülke kuralları ve istisnalar geçerli olmaya devam eder. Tarayıcı ayarlarınızı geri yüklemek için **Bağlantıyı kes**'e tıklayın. Kendi proxy'niz ve yerel ağ geçidi asla başka birinin sunucusuna geçmez.
- **Banka veya yerel site açılmıyor.** Alan adını **Proxy'yi atla**'ya ekleyin ve **Kaydet**'e tıklayın.
- **Parolalı kendi proxy'niz çalışmıyor.** Kullanıcı adını ve parolayı kontrol edin, ardından **Proxy oturum açmaya izin ver**'e tıklayın.
- **Tüm bilgisayar için VPN gerekiyor.** Proxy Workbench masaüstü uygulamasını kullanın: [Engelli siteleri tek düğmeyle açın](connect.tr.md).

## Kendiniz oluşturun

Arşivler [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser) klasöründen oluşturulur. Kendiniz oluşturmak isterseniz kaynak kodu alın ve bu komutu Python 3.11 veya daha yenisiyle çalıştırın. Arşivde yeni düğmeler yoksa güncel kaynak koddan oluşturun.

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
