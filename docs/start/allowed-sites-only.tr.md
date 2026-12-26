---
layout: guide
lang: tr
title: "Yalnızca izin verilen siteler açılıyor"
description: "Ağınızın yalnızca bazı sitelere izin verip vermediğini ve deneyebileceklerinizi öğrenin."
entrance: both
order: 3
---

# Yalnızca izin verilen siteler açılıyor

[English](allowed-sites-only.md)

Bazı ağlarda yalnızca onaylı listedeki siteler açılır. Bu listede bankalar, devlet siteleri ve ülkenizdeki birkaç büyük şirket olabilir. Diğer siteler ve sıradan sunucular yanıt vermez. Bu durum en çok mobil ağlarda görülür.

**Böyle bir ağdan çıkış yolu bulunacağını kimse garanti edemez; uygulama da edemez.** Sonuç operatöre ve bölgeye bağlıdır, bir gün içinde değişebilir.

Birkaç site dışında her şey sizin için kapalıysa, kimse dışarı çıkamaz.

**İhtiyacınız olan düğme: Burada yalnızca izinli sitelerin açılıp açılmadığını denetle**

## Android telefonda

[Workbench VPN](phone-android.tr.md) uygulamamız telefonun ağını doğrudan denetler. Bilgisayar gerekmez.

1. Wi-Fi'yi ve diğer VPN'leri kapatın; telefon artık mobil interneti kullanır.
2. Uygulamayı açıp **Daha fazla**, ardından **Kısıtlı ağlar** seçeneğine dokunun.
3. **Şimdi bak** seçeneğine dokunun.
4. Yanıtı okuyun. Ana sayfada da görünür.
   - **“Normal ağ.”** **Ana sayfa** ve **Bağlan** seçeneklerine dokunun; düğmeye basmanız yeterli.
   - **“Burada yalnızca izin verilen siteler açılıyor.”** 5. adıma geçin.
   - **Net yanıt yok.** Elle deneyin: bankanız açılıyor ama `wikipedia.org` ve `github.com` açılmıyorsa 5. adıma geçin.
5. Ev Wi-Fi'si gibi başka bir ağa bağlanıp **Bağlan** düğmesine dokunun.
6. Başka ağ yok mu? Buradayken **Bağlan** düğmesine dokunun. Uygulama önceden kaydettiği sunucuları dener.

**Önceden hazırlanın.** Aynı sayfada yedekte kaç sunucu olduğu ve yedeğin ne zaman yenilendiği görünür. **Hazırla** düğmesi yedeği hemen toplar; bunu normal bir ağdayken yapın. Uygulama yedeği kendi kendine de yeniler: **Anladım, bağlan** seçeneğiyle ücretsiz sunuculara bir kez izin verin ve Wi-Fi'deyken uygulamayı ara sıra açın. Böyle bir ağın listeleri varsa, uygulama günde bir kez çalışan en fazla 100 sunuculuk yedeğini yeniler.

## Bilgisayarda

1. Telefonda Wi-Fi'yi ve varsa VPN'i kapatıp erişim noktasını açın (iPhone'da **Kişisel Erişim Noktası**). Bilgisayarı telefona bağlayın; artık mobil interneti kullanır.
2. Proxy Workbench'i açıp soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. **Tüm yöntemler ve ayarlar**, ardından **Bir sitenin neden açılmadığını bulun** seçeneğine basın.
4. **Burada yalnızca izinli sitelerin açılıp açılmadığını denetle** seçeneğine basıp yanıtı okuyun.
   - **“Bu ağda izin verilen site listesi yok.”** [Tek düğmeyle bağlanın](connect.tr.md).
   - **“Bu ağda yalnızca izin verilen listedeki siteler açılıyor.”** 5. adıma geçin.
   - **Net yanıt yok.** Uygulama şimdilik üç ülkenin izin verilen sitelerini tanıyor. Başka yerlerde elle deneyin: bankanız açılıyor ama `wikipedia.org` ve `github.com` açılmıyorsa 5. adıma geçin.
5. Ev Wi-Fi'si gibi başka bir ağa bağlanıp **Bağlan** düğmesine basın. Ev internetinde çoğu zaman böyle bir liste olmaz.
6. Başka ağ yok mu? Buradayken **Bağlan** düğmesine basın. Uygulama önceden kaydettiği sunucuları dener.

<img src="../assets/screenshots/open/allowed-check.webp" alt="İzinli site listesi denetiminin yanıtı" width="440">

iPhone kullanıyor ve bilgisayar yanınızda değil mi? Telefonda bankanız açılıyor ama `wikipedia.org` ve `github.com` açılmıyorsa böyle bir liste olabilir.

## İnternet hâlâ açıkken hazırlanın

Böyle bir ağda artık hiçbir şey indirilemez. Bu nedenle bilgisayardaki uygulama sunucuları önceden kaydeder.

1. Bir kez **Bağlan** düğmesine basın ve **Anladım, bağlanın** düğmesiyle ücretsiz sunuculara izin verin.
2. Uygulamayı ara sıra çalıştırın. Günde bir kez, en fazla 200 çalışan sunucudan oluşan yedeği yeniler ve bilgisayarınızda saklar.
3. Bu yedeği yakınlarınıza da verin: [uygulamayı internet olmadan paylaşın](without-internet.tr.md).

Ağ açıkken bu sunuculardan hangilerinin ağ kapanınca çalışacağını kimse bilemez. Bazıları çalışır, bazen hiçbiri çalışmaz.

## Son yol: kendi giriş sunucunuz

Biri yurt dışında, diğeri ülkenizde olmak üzere iki sunucu kiralarsınız. Bu ücretlidir; ağın izin vermediği her adres de size mal olur. Ülkenizdeki sunucunun barındırma şirketi, sunucuyu kimin kiraladığını bilir ve yetkililere bilgi vermek zorunda kalabilir. Kurallar ülkeye göre değişir; önce kendi ülkenizdekileri öğrenin. [Nasıl çalıştığını öğrenin](own-entry-server.tr.md)

## İşe yaramadıysa

- **Denetim net yanıt vermiyor.** Şimdilik çoğu ülkede bu normaldir: yukarıda anlatıldığı gibi elle deneyin. Olmazsa birkaç dakika bekleyip yeniden deneyin; kısıtlamalar gelip gidebilir.
- **Dün çalışıyordu.** Liste değişmiş olabilir. Başka ağı yeniden deneyin.
- **Yalnızca aramanız veya mesaj yazmanız gerekiyor.** Normal telefon görüşmeleri ve SMS için internet gerekmez.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
