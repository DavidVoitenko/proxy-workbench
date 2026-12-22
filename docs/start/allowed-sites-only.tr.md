---
layout: guide
lang: tr
title: "Yalnızca izin verilen siteler açılıyor"
description: "Ağınızın yalnızca bazı sitelere izin verip vermediğini ve deneyebileceklerinizi öğrenin."
entrance: open
order: 10
---

# Yalnızca izin verilen siteler açılıyor

[English](allowed-sites-only.md)

Bazı ağlarda yalnızca onaylı listedeki siteler açılır. Bu listede bankalar, devlet siteleri ve ülkenizdeki birkaç büyük şirket olabilir. Diğer siteler ve sıradan sunucular yanıt vermez. Bu durum en çok mobil ağlarda görülür.

**Böyle bir ağdan çıkış yolu bulunacağını kimse garanti edemez; uygulama da edemez.** Sonuç operatöre ve bölgeye bağlıdır, bir gün içinde değişebilir.

**İhtiyacınız olan düğme: Burada yalnızca izinli sitelerin açılıp açılmadığını denetle**

## Ne yapmalısınız

1. Telefonda Wi-Fi'yi ve varsa VPN'i kapatın, sonra internet paylaşımını açın (iPhone'da **Kişisel Erişim Noktası**). Bilgisayarı telefona bağlayın; artık mobil interneti kullanıyor.
2. Proxy Workbench'i açın ve soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) ve [güvenle açın](../download-warnings.md#if-your-system-warns-about-a-download).
3. **Bir site açılmıyor mu?** düğmesine basın.
4. **Burada yalnızca izinli sitelerin açılıp açılmadığını denetle** düğmesine basın ve yanıtı okuyun.
   - **“Bu ağda izin verilen site listesi yok.”** [Tek düğmeye basmanız](connect.tr.md) yeterli.
   - **“Bu ağda şu anda yalnızca izin verilen siteler açılıyor.”** 5. adıma geçin.
   - **Net yanıt yok.** Şimdilik uygulama yalnızca bir ülkedeki izin verilen siteleri tanıyor. Başka yerlerde elle deneyin: bankanız açılıyor ama `wikipedia.org` ve `github.com` açılmıyorsa 5. adıma geçin.
5. Ev Wi-Fi'si gibi başka bir ağa bağlanıp **Bağlan** düğmesine basın. Ev internetinde çoğu zaman böyle bir liste olmaz.
6. Başka ağ yok mu? Buradayken **Bağlan** düğmesine basın. Uygulama önceden kaydettiği sunucuları dener.

<img src="../assets/screenshots/open/allowed-check.webp" alt="İzinli site listesi denetiminin yanıtı" width="440">

Bilgisayar yanınızda değil mi? Telefonda bankanız açılıyor ama `wikipedia.org` ve `github.com` açılmıyorsa böyle bir liste olabilir.

## İnternet hâlâ açıkken hazırlanın

Böyle bir ağda artık hiçbir şey indirilemez. Bu nedenle uygulama sunucuları önceden kaydeder.

1. Bir kez **Bağlan** düğmesine basın ve **Anladım, bağlan** düğmesiyle ücretsiz sunuculara izin verin.
2. Uygulamayı ara sıra çalıştırın. Günde bir kez, en fazla 200 çalışan sunucudan oluşan yedeği yeniler ve bilgisayarınızda saklar.
3. Bu yedeği yakınlarınıza da verin: [uygulamayı internet olmadan paylaşın](without-internet.tr.md).

Ağ açıkken bu sunuculardan hangilerinin ağ kapanınca çalışacağını kimse bilemez. Bazıları çalışır, bazen hiçbiri çalışmaz.

## Son yol: kendi giriş sunucunuz

Biri yurt dışında, diğeri ülkenizde olmak üzere iki sunucu kiralarsınız. Bu ücretlidir; ağın izin vermediği her adres de size mal olur. Ülkenizdeki sunucunun barındırma şirketi, sunucuyu kimin kiraladığını bilir ve yetkililere bilgi vermek zorunda kalabilir. Kurallar ülkeye göre değişir; önce kendi ülkenizdekileri öğrenin. [Nasıl çalıştığını öğrenin](own-entry-server.tr.md)

## İşe yaramadıysa

- **Denetim net yanıt vermiyor.** Şimdilik çoğu ülkede bu normaldir: 4. adımda anlatıldığı gibi elle deneyin. Olmazsa birkaç dakika bekleyip yeniden deneyin; kısıtlamalar gelip gidebilir.
- **Dün çalışıyordu.** Liste değişmiş olabilir. Başka ağı yeniden deneyin.
- **Yalnızca aramanız veya mesaj yazmanız gerekiyor.** Normal telefon görüşmeleri ve SMS için internet gerekmez.
