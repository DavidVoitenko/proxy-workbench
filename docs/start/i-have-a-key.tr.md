---
layout: guide
lang: tr
title: "Anahtarım var, bağlanmak istiyorum"
description: "Size verilen anahtarı yapıştırın, tek bir düğmeye basın ve engellenen siteleri açın."
entrance: open
order: 2
---

# Anahtarım var, bağlanmak istiyorum

[English](i-have-a-key.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **3.3.3'ten yeni bir sürüm gerekiyor.** Sürüm numarası, uygulama sayfasının en altında yazar. [Sürümler listesinde](https://github.com/DavidVoitenko/proxy-workbench/releases) daha yenisi yoksa bu düğmeler uygulamaya henüz gelmemiş demektir.
<!-- {% endcomment %} -->

Anahtar, bilgisayarınızın başka bir ülkedeki bir sunucuyu kullanmasını sağlayan bir satır yazıdır. Engellenen siteler de böylece bu sunucu üzerinden açılır. Anahtarı bir VPN hizmetinden, bir tanıdığınızdan veya [kendi sunucunuzdan](own-server.tr.md) alırsınız.

**Size gereken düğme: Bağlan**

## Ne yapmalısınız

1. Proxy Workbench'i açın ve solda **Açık internet** bölümünü seçin. İlk seferinde **Engellenen siteleri açmak** seçeneğine tıklayın. Uygulama sizde henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.html) ve [güvenle açın](../download-warnings.md#if-your-system-warns-about-a-download).
2. Anahtarın tamamını, ilk harfinden son harfine kadar kopyalayın. `vless://`, `ss://`, `trojan://` veya benzer bir şeyle başlar.
3. Anahtarı büyük kutuya yapıştırın ve **Anahtar ekle** düğmesine tıklayın. Büyük, yeşil bir düğme çıkar. Proxy de olur, satıcının yazdığı biçimde: `adres:port:kullanıcı:parola`, tablo veya “Login: …” gibi satırlar.
4. O düğmeye tıklayın. Üzerinde **Bağlan** yazar. İlk seferinde **İndir ve bağlan** yazar: uygulama kendi eksik parçasını indirir, yaklaşık 20 MB. Bu normaldir.
5. **Bağlandı. Siteleri açabilirsiniz** yazısını bekleyin.
6. Daha önce açılmayan siteyi açın.

<!-- screenshot: ../assets/screenshots/open/key-connected.png | alt: Uygulamada şu yazıyor: Bağlandı. Siteleri açabilirsiniz -->

**İşiniz bitti mi? Her zaman Bağlantıyı kes düğmesine tıklayın.** Siz bağlıyken uygulama bilgisayarın ağ ayarlarını değiştirir. Bir çökmeden veya elektrik kesintisinden sonra internet yoksa uygulamayı başlatın: ayarları eski hâline getirir. **Ayarları geri yükle** düğmesini görürseniz ona tıklayın. Bu paragrafın fotoğrafını çekin: internet yokken bu sayfayı açamazsınız. Uygulamayı bağlantıyı kesmeden mi kapattınız? Bir sonraki açılışta kendiliğinden bağlanır.

> Sunucunun sahibi hangi siteleri açtığınızı görebilir. Yalnızca güvendiğiniz kişilerin ve hizmetlerin anahtarlarını kullanın.
>
> Bu proje anahtar satmaz ve göndermez. Size anahtar vermek için hiç kimsenin SMS ile gelen koda veya banka parolanıza ihtiyacı yoktur. Bunları isteyen kişi dolandırıcıdır.

## İşe yaramadıysa

- **Size `https://` ile başlayan bir bağlantı verildi.** Anahtar diye verildiyse bu bir aboneliktir: aynı şekilde yapıştırın, bir seferde birkaç anahtar getirir. Sıradan bir sitenin adresi buraya uymaz.
- **“Bu bir anahtara benzemiyor.”** Satırın bir parçası eksik. Yeniden kopyalayın.
- **“Hiçbir anahtar yanıt vermedi.”** Sunucu kapalı veya engellenmiş. Başka bir anahtar isteyin ya da [ağın neyi engellediğini öğrenin](site-does-not-open.tr.md).
- **“Bağlantı bileşeni indirilemedi.”** Bu parça GitHub'dan gelir, ağınız da GitHub'ı engelliyor olabilir. Başka bir ağ deneyin, örneğin telefonunuzun mobil internetini.
- **Mac parolanızı istiyor.** Bazı Mac'ler ağ ayarları değişmeden önce bunu yapar. Pencere sisteme aittir, uygulama parolayı görmez.
- **Bir banka veya devlet hizmeti açılmıyor.** Onu kullanırken **Bağlantıyı kes** düğmesine tıklayın. Bir dahaki sefere bununla uğraşmamak için **Anahtarlar ve ayarlar**, ardından **Hangi siteler bağlantıdan geçsin** bölümünü açın. **Şunlar dışında hepsi** seçeneğini seçin, siteyi yazın ve **Kaydet** düğmesine tıklayın.
- **Bir program hâlâ hiçbir şey açmıyor.** “Bağlandı” yazısı tarayıcılar ve çoğu program için geçerlidir. Bazı programlar bilgisayarın ayarlarına bakmaz ve eskisi gibi anahtarı kullanmadan internete çıkar. **Ayrıntılar** bölümünü açın ve oradaki **Yerel adres** bilgisini o programın proxy ayarlarına girin.

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
