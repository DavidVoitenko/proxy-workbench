---
layout: guide
lang: tr
title: "Engelli siteleri tek düğmeyle açın"
description: "Bağlan'a basın. Uygulama ücretsiz olarak ve hesap gerektirmeden çalışan bir yol arar."
entrance: open
order: 1
---

# Engelli siteleri tek düğmeyle açın

[English](connect.md)

Bu, bilgisayarınız için ücretsiz bir VPN'dir. Tek bir düğmeye basarsınız, uygulama da çalışan bir yol arar. Hesap açmanız veya ayar yapmanız gerekmez.

**Size gereken düğme: Bağlan**

## Ne yapmalısınız

1. Proxy Workbench'i açın ve soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Bağlan** düğmesine basın. İlk seferinde uygulama ücretsiz sunucularla ilgili soru sorar. Bunları yabancılar işletir ve hangi siteleri açtığınızı görür: siteleri açmak ve video izlemek için uygundur, parola girmek ve banka işlemleri için uygun değildir. **Anladım, bağlanın** düğmesine veya onlarsız devam etmek için **Yalnızca başkalarının sunucuları olmadan** seçeneğine basın.
3. Bekleyin; genellikle bir dakikadan kısa sürer.
4. **Bağlandınız** veya **Açık, sunucusuz** yazısını görünce daha önce açılmayan siteyi açın.
5. İşiniz bittiğinde **Bağlantıyı kes** düğmesine basın.

![Uygulama bağlı: büyük yuvarlak düğme, ülke ve hız](../assets/screenshots/open/connected.tr.webp)

> **Bilmeniz gereken bir şey var.** Uygulama ücretsiz bir proxy üzerinden veya sunucusuz bir yolla bağlandığında internet sağlayıcınız hangi siteleri açtığınızı yine görür.

## İşe yaramadıysa

[Üç soru, tek adım](it-does-not-work.tr.md#tree)

- **“Henüz olmadı”.** İnternet çalışıyor, ancak bu ağ uygulamanın bulduğu tüm yolları engelliyor. **Yeniden deneyin** düğmesine basın.
- **İşe yaramadı.** Uygulamayı açık bırakıp başka bir Wi-Fi ağına veya telefonunuzun erişim noktasına bağlanın. Uygulama bir buçuk saat boyunca yeni bir ağ fark edip kendi kendine yeniden arar. Bir şey olmuyor mu? **Yeniden deneyin** düğmesine basın.
- **“Bu ağ önce oturum açmanızı veya ödeme yapmanızı istiyor.”** Tarayıcıda herhangi bir siteyi açıp gerekeni yapın. Arama kendiliğinden devam eder.
- **Hiçbiri işe yaramıyor.** Daha sonra veya başka bir ağda yeniden deneyin; ücretsiz sunucular gelip gider. Satın aldığınız bir proxy varsa [onun üzerinden bağlanın](own-proxy.tr.md).
- **Bir site hâlâ açılmıyor.** **Tüm yöntemler ve ayarlar**, ardından **Bir sitenin neden açılmadığını bulun** seçeneğine basın ve [adresini yazın](site-does-not-open.tr.md).
- **Bir program VPN'i kullanmıyor.** [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini açın.
- **Banka çalışmıyor.** Bankayı kullanırken **Bağlantıyı kes** düğmesine basın veya [bankanın VPN dışında açılmasını sağlayın](whole-computer.tr.md#yalnızca-bazı-siteler).
- **Bir çökmeden sonra internet kesildi.** Uygulamayı yeniden başlatın. [Ayrıntılı bilgi](it-does-not-work.tr.md#internet-tamamen-kesildi).

## Burada yapabilecekleriniz

- **Ülke seçin.** **Ülke** düğmesine basın. Başlangıçta **En hızlısı** seçilidir. Bağlıyken ülkenin adının yazdığı karta basın.
- **Basit görünüm ve sonraki adımlar.** İlk ekran, her iki bölümün de menüde kaldığını ve başlangıç sayfasının pencerenin altından değiştirilebileceğini belirtir. **Basit görünüm** yalnızca tek bir büyük bağlantı düğmesi ve güvenlik mesajları bırakır. Boş ekranlar ve hata mesajları, sıradaki adım için tek ve net bir düğme gösterir.
- **Sunucu bozulunca bir şey yapmayın.** Uygulama kendiliğinden sıradaki sunucuya geçer. Size ait sunucu veya proxy’lerden hiçbiri yanıt vermezse uygulama, başka birinin sunucusunu kullanmadan önce size sorar. Siz yanıt verene kadar hiçbir site açılmaz.
- **Sayfayı kapatın.** Bağlantı sürer. Bağlantıyı kesmek için Proxy Workbench'i yeniden açın. Mac'te saatin yanındaki menüden de kesebilirsiniz.
- **Bilgisayarı yeniden başlatın.** **Tüm yöntemler ve ayarlar → Bağlantıdan geçecek siteleri seçin** bölümünde **Bilgisayar açıldığında bağlanın** kutusunu işaretleyin; uygulama açılır ve yeniden bağlanır. **Tüm bilgisayar** açıksa her seferinde sistem izin istediğinden **Bağlan** düğmesine kendiniz basın.
- **Açılması gereken siteleri belirtin.** **Tüm yöntemler ve ayarlar**, ardından **Açılması gereken siteleri belirleyin** ve **Hangi siteler açılmalı?** düğmelerine basın. En fazla sekiz site yazıp **Kaydet** düğmesine basın. Uygulama yalnızca hepsini açan bir yol üzerinden bağlanır.
- **Adresinizi her zaman gizleyin.** <a id="always-hide"></a>Bazı yollar siteyi sunucu kullanmadan açar; bu durumda site kendi adresinizi görür. **Tüm yöntemler ve ayarlar**, ardından **Bağlantıdan geçecek siteleri seçin** düğmesine basın. **Adresimi her zaman gizle** kutusunu işaretleyip **Kaydet** düğmesine basın. Uygulama bu yolları kullanmaz. Tarayıcıdaki sesli veya görüntülü görüşmeler ve bazı programlar yine de VPN dışından geçebilir; [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini de açın.

<a id="one-command"></a>

## Tek komutla yükleyin

Önce Proxy Workbench'ten çıkın. Betiği çalıştırmadan önce okumak için yalnızca `|` işaretinden önceki bölümü çalıştırın.

**macOS ve Linux**

```sh
curl -fsSL https://proxyworkbench.com/install.sh | sh
```

**Windows PowerShell 5.1 veya daha yenisi**

```powershell
irm https://proxyworkbench.com/install.ps1 | iex
```

Betik, bilgisayarınız için en son sürümü seçer ve SHA-256 özetini GitHub'daki değerle karşılaştırır. Bu işlem yayıncıyı doğrulamaz. Mac'te `~/Applications` klasörüne bakın ve [ilk açılış uyarısını okuyun](../program/download-warnings.md). Linux'ta menü girişi ve `~/.local/bin/proxy-workbench` oluşturulur. Windows, yükleyiciyi hesabınız için çalıştırır.

- **Önizleme** için `| sh` yerine `| PW_DRY_RUN=1 sh` yazın. PowerShell'de önce `$env:PW_DRY_RUN='1'` komutunu çalıştırın.
- **Sürüm seçmek** için aynı şekilde `PW_DRY_RUN` yerine `PW_VERSION` ve `1` yerine `4.2.0` gibi bir numara yazın.
- **Verilerinizi koruyarak uygulamayı kaldırmak** için `| sh` yerine `| sh -s -- --uninstall` yazın. Yeni bir PowerShell penceresinde `$env:PW_UNINSTALL='1'` komutunu ve ardından yukarıdaki Windows komutunu çalıştırın. Ayarı temizlemek için o pencereyi kapatın. Uygulama önce sistem ayarlarını geri yükler. Bu işe yaramazsa uygulama yerinde kalır ve betik [ne yapmanız gerektiğini](remove-the-app.tr.md) söyler.

Linux ve macOS'te betik, başarılı olduğunu bildirmeden önce yeni uygulamayı bir kez başlatır. Sisteminiz uygulamayı çalıştıramıyorsa betik nedenini ve neyin işe yarayacağını belirtir. Komut, uygulama [kendini güncelledikten](../program/auto-update.md) sonra da çalışmaya devam eder. Bu betikten veya sürümlerimizden gelmeyen bir dosyaya dokunulmaz.

## Deneyimli kullanıcılar için

- **Tor.** **Tüm yöntemler ve ayarlar**, ardından **Deneyimli kullanıcılar için** ve **Tor** düğmelerine basın. Uygulama sunuyorsa **Tor’u indir** düğmesine, sonra **Aç** düğmesine basın, ilk sayfaya dönüp **Bağlan** düğmesine basın. Tor yavaştır. İnternet sağlayıcınız Tor kullandığınızı görebilir ama hangi siteleri açtığınızı göremez.
- **Cloudflare WARP.** Cloudflare şirketi üzerinden ücretsiz bir yol daha. **Tüm yöntemler ve ayarlar**, ardından **Deneyimli kullanıcılar için** ve **Cloudflare WARP** düğmelerine basın. **Cloudflare koşullarını kabul ediyorum** kutusunu işaretleyip **Anahtar al** düğmesine basın. Ardından **Bağlan** düğmesine yeniden basın.
- **Daha fazlası.** [Kendi sunucunuzu bağlayın](i-have-a-key.tr.md) veya [internetinizi paylaşın](help-relatives.tr.md).

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
