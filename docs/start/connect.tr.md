---
layout: guide
lang: tr
title: "Engelli siteleri tek düğmeyle açın"
description: "Bağlan'a basın. Uygulama ücretsiz olarak ve hesap gerektirmeden çalışan bir yol bulur."
entrance: open
order: 1
---

# Engelli siteleri tek düğmeyle açın

[English](connect.md)

Bu, bilgisayarınız için ücretsiz bir VPN'dir. Tek bir düğmeye basarsınız, uygulama da çalışan bir yol arar. Hesap açmanız veya ayar yapmanız gerekmez.

**Size gereken düğme: Bağlan**

## Ne yapmalısınız

1. Proxy Workbench'i açın ve soldan **Açık internet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) ve [güvenle açın](../download-warnings.md#if-your-system-warns-about-a-download). Büyük, yuvarlak bir düğme göreceksiniz.
2. **Bağlan** düğmesine basın. İlk seferinde uygulama ücretsiz sunucuları kullanıp kullanmayacağınızı sorar.
3. **Anladım, bağlan** düğmesine basın. Bu sunucuları kullanmak istemiyorsanız **Başkalarının sunucuları olmadan bağlan** seçeneğine basın. Böylece uygulamanın deneyebileceği yollar azalır.
4. Bekleyin; genellikle bir dakikadan kısa sürer. **Sunucu aranıyor** yazısını ve arama adımlarını görürsünüz. İlk seferinde uygulama eksik bir parçasını da indirir; yaklaşık 20 MB'tır.
5. **Bağlandınız** yazısını görünce daha önce açılmayan siteyi açın.
6. İşiniz bittiğinde **Bağlantıyı kes** düğmesine basın.

![Uygulama bağlı: büyük yuvarlak düğme, ülke ve hız](../assets/screenshots/open/connected.webp)

**Bilmeniz gereken bir şey var.** Ücretsiz sunucular başkalarına aittir. Sunucu sahibi hangi siteleri açtığınızı görebilir. Site gezmek ve video izlemek için kullanılabilir; parola ve banka işlemlerinde kullanmayın.

## İşe yaramadıysa

- **“Henüz olmadı”.** İnternet çalışıyor, ancak bu ağ uygulamanın bulduğu tüm yolları engelliyor. **Yeniden dene** düğmesine basın.
- **İşe yaramadı.** Başka bir Wi-Fi ağına veya telefonunuzun erişim noktasına bağlanıp **Bağlan** düğmesine basın.
- **Hiçbiri işe yaramıyor.** **Yakınımdaki birinden paylaşmasını iste** seçeneğine basın. Sitelerin açıldığı bir yerde yaşayan biri [internetini sizinle paylaşabilir](help-relatives.tr.md).
- **Eksik parça inmiyor.** Düğmeye yeniden basın; indirme kaldığı yerden sürer.
- **Bir site hâlâ açılmıyor.** **Site açılmıyor mu?** düğmesine basın ve [adresini yazın](site-does-not-open.tr.md).
- **Bir program VPN'i kullanmıyor.** [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini açın.
- **Banka çalışmıyor.** Bankayı kullanırken **Bağlantıyı kes** düğmesine basın veya [bankanın VPN dışında açılmasını sağlayın](whole-computer.tr.md#yalnızca-bazı-siteler).
- **Bir çökmeden sonra internet kesildi.** Uygulamayı yeniden başlatın. [Ayrıntılı bilgi](it-does-not-work.tr.md#internet-tamamen-kesildi).

## Burada yapabilecekleriniz

- **Ülke seçin.** **Ülke** düğmesine basın. Başlangıçta **En hızlısı** seçilidir.
- **Sunucu bozulunca bir şey yapmayın.** Uygulama kendiliğinden sıradaki sunucuya geçer.
- **Sayfayı kapatın.** Bağlantı sürer. Saatin yanındaki menüde bağlantıyı görebilir ve kesebilirsiniz.
- **Bilgisayarı yeniden başlatın.** Bağlıysanız uygulama açılırken yeniden bağlanır.
- **Açılması gereken siteleri belirtin.** **Tüm yollar ve ayarlar**, ardından **Bağlantıdan hangi sitelerin geçeceğini seçin** düğmesine basın. Uygulama, belirttiğiniz sekiz siteye kadar hepsini açan bir sunucu üzerinden bağlanır.
- **Adresinizi her zaman gizleyin.** Bazı yollar siteyi sunucu kullanmadan açar; bu durumda site kendi adresinizi görür. **Adresimi her zaman gizle** seçeneğini işaretlerseniz uygulama bu yolları kullanmaz.
- **Tor kullanın.** Tor Browser'ı [torproject.org](https://www.torproject.org/) adresinden indirin. **Tüm yollar ve ayarlar** bölümünde **Tor**'u açıp **Aç** düğmesine, ardından **Bağlan** düğmesine basın. Tor yavaştır. İnternet sağlayıcınız Tor kullandığınızı görebilir ama hangi siteleri açtığınızı göremez.
- **Cloudflare WARP kullanın.** Bu seçenek de **Tüm yollar ve ayarlar** bölümündedir. Ücretsizdir; Cloudflare'ın koşullarını kabul etmeniz gerekir.
