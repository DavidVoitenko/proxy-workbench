---
layout: guide
lang: tr
title: "İzinli sitelerin olduğu bir ağ için kendi giriş sunucunuz"
description: "Daha fazla ödeme yapmadan önce bir adresi deneyin, sonra iki sunucuyu tek bir bağlantıda birleştirin."
entrance: expert
order: 32
---

# İzinli sitelerin olduğu bir ağ için kendi giriş sunucunuz

[English](own-entry-server.md)

Önce [Yalnızca izin verilen siteler açılıyor](allowed-sites-only.tr.md) sayfasını okuyun. Ücretleri, kimlerin kimliğinizi bileceğini ve sonucun neden garanti edilemeyeceğini anlatır.

Şimdilik uygulama yalnızca bir ülkenin izin verilen sitelerini biliyor; bu yöntem de bu bilgiye ihtiyaç duyar. Başka yerlerde ilk denetim net bir yanıt vermez.

[Yurt dışında kendi sunucunuz](own-server.tr.md) ve ülke içinde kiralayacağınız ikinci bir sunucu, yani giriş sunucusu için para gerekir. Devam etmeden önce uygulama, ağın bu sunucunun adresine izin verip vermediğini denetler.

**İhtiyacınız olan düğme: Bu bilgisayardan denetle**

## Ne yapmalısınız

Proxy Workbench'i açıp soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **Tüm yöntemler ve ayarlar → Bir sitenin neden açılmadığını bulun** düğmesine, ardından **Burada yalnızca bazı siteler açılıyor** düğmesine basın. Uygulama sizi yedi adımda yönlendirir.

1. **Ağı denetleyin.** VPN varsa kapatın ve bilgisayarı [telefonunuzun erişim noktasına](allowed-sites-only.tr.md#bilgisayarda) bağlayın. **Bu bilgisayardan denetle** düğmesine basın.
2. **Yurt dışında bir sunucu.** Yurt dışındaki sunucunuzu seçip **Devam et** düğmesine basın.
3. **Sunucu kimin adına.** Uyarıyı okuyun. Yalnızca kabul ediyorsanız devam edin: **Sağlayıcının kim olduğumu bildiğini anlıyorum** kutusunu işaretleyip **Devam et** düğmesine basın.
4. **Ülke içinde sunucu kiralayın.** Saatlik kiralayabileceğiniz en ucuz sunucuyu alın. Uygulamanın gösterdiği `ssh-ed25519` ile başlayan satırı, sipariş sırasında SSH anahtarı sorulan yere yapıştırın. Yeni sunucunun adresini yazıp **Devam et** düğmesine basın.
5. **Adresini denetleyin.** Telefonun erişim noktasına yeniden bağlanıp **Bu bilgisayardan denetle** düğmesine basın. Bu denetim belirleyicidir.
   - **Adres açılıyor.** 6. adıma geçin.
   - **Açılmıyor.** Önce yeni bir adres alın, sonra eski sunucuyu silin. Yoksa aynı adresi yeniden alabilirsiniz. Yeni adresi yazıp **Başka adres al** düğmesine basın.
6. **Sunucuyu ayarlayın.** Bilgisayarı her zamanki internetine bağlayıp **Ayarlamaya başla** düğmesine basın. Parmak izini barındırma sitesindekiyle karşılaştırın. Aynıysa **Aynılar** düğmesine basın, değişiklik listesini okuyun ve **Sunucuyu ayarla** düğmesine basın.
7. **İki sunucuyu birlikte denetleyin.** Erişim noktasına dönüp **Bu bilgisayardan denetle** düğmesine basın. **Her şey çalışıyor** yazdığında **Bağlan** düğmesine basın.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: Uygulama, ağın giriş sunucusunun adresine izin verip vermediğini gösteriyor -->

**Bilmeniz gereken bir şey var.** Başlamadan önce ne kadar para kaybetmeyi göze alabileceğinize karar verin. Uygulama ödediğiniz tutarı toplar; böylece ne kadar harcadığınızı görürsünüz.

## İşe yaramadıysa

- **Arka arkaya üç adres geçmedi.** **Başka sağlayıcı** düğmesine basın veya burada durun. Aynı yerde daha çok denemek genellikle işe yaramaz.
- **Bu bilgisayardan denetleyemiyorsunuz.** **Oradaki birinden iste** seçeneği bir bağlantı oluşturur. O kişi bağlantıyı uygulamasında açıp yanıtı size gönderir.
- **Çalışıyordu, sonra durdu.** Aynı bölümü açıp yeniden denetleyin. Uygulama iki sunucudan hangisinin yanıt vermediğini söyler.
- **Vazgeçtiniz.** Ödemeye devam etmemek için barındırma sitelerinden iki sunucuyu da silin.

Olmadı mı? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
