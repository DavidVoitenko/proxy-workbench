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

1. Proxy Workbench'i açın ve soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download). Büyük, yuvarlak bir düğme göreceksiniz.
2. **Bağlan** düğmesine basın. İlk seferinde uygulama ücretsiz sunucuları kullanıp kullanmayacağınızı sorar.
3. **Anladım, bağlan** düğmesine basın. Bu sunucuları kullanmak istemiyorsanız **Yalnızca başkalarının sunucuları olmadan** seçeneğine basın. Böylece uygulamanın deneyebileceği yollar azalır.
4. Bekleyin; genellikle bir dakikadan kısa sürer. **Sunucu aranıyor** yazısını ve arama adımlarını görürsünüz. İlk seferinde uygulama eksik bir parçasını da indirir; yaklaşık 20 MB'tır.
5. **Bağlandınız** veya **Açık, sunucusuz** yazısını görünce daha önce açılmayan siteyi açın.
6. İşiniz bittiğinde **Bağlantıyı kes** düğmesine basın.

![Uygulama bağlı: büyük yuvarlak düğme, ülke ve hız](../assets/screenshots/open/connected.webp)

**Bilmeniz gereken bir şey var.** Ücretsiz sunucular başkalarına aittir. Sunucu sahibi hangi siteleri açtığınızı görebilir. Site gezmek ve video izlemek için kullanılabilir; parola ve banka işlemlerinde kullanmayın. Uygulama ücretsiz proxy veya sunucusuz bir yol kullandığında internet sağlayıcınız da hangi siteleri açtığınızı görür.

## İşe yaramadıysa

- **“Henüz olmadı”.** İnternet çalışıyor, ancak bu ağ uygulamanın bulduğu tüm yolları engelliyor. **Yeniden dene** düğmesine basın.
- **İşe yaramadı.** Uygulamayı açık bırakıp başka bir Wi-Fi ağına veya telefonunuzun erişim noktasına bağlanın. Uygulama yarım saat boyunca yeniden arama yapar. Olmazsa **Yeniden dene** düğmesine basın.
- **“Bu ağda önce oturum açın veya ödeme yapın.”** Tarayıcıda bir site açıp istenenleri yapın. Arama kendiliğinden devam eder.
- **Hiçbiri işe yaramıyor.** Daha sonra veya başka bir ağda yeniden deneyin; ücretsiz sunucular gelip gider. Satın aldığınız bir proxy varsa [onun üzerinden bağlanın](own-proxy.tr.md).
- **Eksik parça inmiyor.** Düğmeye yeniden basın; indirme kaldığı yerden sürer.
- **Bir site hâlâ açılmıyor.** **Bir site açılmıyor mu?** düğmesine basın ve [adresini yazın](site-does-not-open.tr.md).
- **Bir program VPN'i kullanmıyor.** [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini açın.
- **Banka çalışmıyor.** Bankayı kullanırken **Bağlantıyı kes** düğmesine basın veya [bankanın VPN dışında açılmasını sağlayın](whole-computer.tr.md#yalnızca-bazı-siteler).
- **Bir çökmeden sonra internet kesildi.** Uygulamayı yeniden başlatın. [Ayrıntılı bilgi](it-does-not-work.tr.md#internet-tamamen-kesildi).

## Burada yapabilecekleriniz

- **Ülke seçin.** **Ülke** düğmesine basın. Başlangıçta **En hızlısı** seçilidir. Bağlıyken ülkenin adının yazdığı karta basın.
- **Sunucu bozulunca bir şey yapmayın.** Uygulama kendiliğinden sıradaki sunucuya geçer. Ücretsiz sunuculara izin verdiyseniz, kendi proxy’nizle başlamış olsanız bile uygulama yabancıların sunucularından birini kullanabilir.
- **Sayfayı kapatın.** Bağlantı sürer. Bağlantıyı kesmek için Proxy Workbench'i yeniden açın. Mac'te saatin yanındaki menüden de kesebilirsiniz.
- **Bilgisayarı yeniden başlatın.** **Tüm yollar ve ayarlar → Bağlantıdan geçecek siteleri seç** bölümünde **Bilgisayar açıldığında bağlan** kutusunu işaretleyin; uygulama açılır ve yeniden bağlanır. **Tüm bilgisayar** açıksa her seferinde sistem izin istediğinden **Bağlan** düğmesine kendiniz basın.
- **Açılması gereken siteleri belirtin.** **Tüm yöntemler ve ayarlar**, ardından **Açılması gereken siteleri belirle** ve **Hangi siteler açılmalı?** düğmelerine basın. En fazla sekiz site yazıp **Kaydet** düğmesine basın. Uygulama hepsini açan bir yol üzerinden bağlanır.
- **Adresinizi her zaman gizleyin.** Bazı yollar siteyi sunucu kullanmadan açar; bu durumda site kendi adresinizi görür. **Tüm yöntemler ve ayarlar**, ardından **Bağlantıdan geçecek siteleri seç** düğmesine basın. **Adresimi her zaman gizle** kutusunu işaretleyip **Kaydet** düğmesine basın. Uygulama bu yolları kullanmaz. Tarayıcı aramaları ve bazı programlar yine de VPN dışından geçebilir; [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini de açın.

## Deneyimli kullanıcılar için

- **Tor.** Tor Browser'ı [torproject.org](https://www.torproject.org/) adresinden indirin. **Tüm yöntemler ve ayarlar**, ardından **Deneyimli kullanıcılar için** ve **Tor** düğmelerine basın. **Aç** düğmesine basın, ilk sayfaya dönüp **Bağlan** düğmesine basın. Tor yavaştır. İnternet sağlayıcınız Tor kullandığınızı görebilir ama hangi siteleri açtığınızı göremez.
- **Cloudflare WARP.** **Tüm yöntemler ve ayarlar**, ardından **Deneyimli kullanıcılar için** ve **Cloudflare WARP** düğmelerine basın. **Cloudflare koşullarını kabul ediyorum** kutusunu işaretleyip **Anahtar al** düğmesine basın.
- **Daha fazlası.** [Kendi sunucunuzu bağlayın](i-have-a-key.tr.md) veya [internetinizi paylaşın](help-relatives.tr.md).

Olmadı mı? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
