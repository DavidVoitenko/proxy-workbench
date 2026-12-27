---
layout: guide
lang: tr
title: "Windows için kayıtsız ücretsiz VPN"
description: "Proxy Workbench'i Windows 10 veya 11'e hesap ve reklam olmadan kurun, dosyayı doğrulayın ve tek düğmeyle bağlanın."
entrance: open
order: 61
---

# Windows için kayıtsız ücretsiz VPN

[English](free-vpn-windows.md)

Proxy Workbench, Windows 10 ve 11 (64 bit) için hesap, reklam ve belge istemeyen ücretsiz, açık kaynaklı bir VPN’dir. **Bağlan** düğmesine basın; uygulama çalışan bir sunucu veya proxy ararken tarayıcı ayarlarınızın kolayca geri yüklenmesini sağlar.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.tr.html">Proxy Workbench’i indir</a></p>

## Windows’ta nasıl bağlanılır

1. [İndirme sayfasından](https://proxyworkbench.com/download.tr.html) Windows yükleyicisini (veya taşınabilir arşivi) indirin ve açmadan önce SHA-256 sağlama toplamını karşılaştırın. PowerShell de kullanabilirsiniz: `irm https://proxyworkbench.com/install.ps1 | iex` ([tek komut ayrıntıları](connect.tr.md#one-command)).
2. Dosyayı çalıştırın. Windows “Windows bilgisayarınızı korudu” uyarısı gösterirse **Daha fazla bilgi** ve **Yine de çalıştır** düğmesine tıklayın ([neden uyarır](../program/download-warnings.md#if-your-system-warns-about-a-download)).
3. Proxy Workbench’i açın, soldan **İnternet** bölümünü seçin ve **Bağlan** düğmesine basın.
4. Ücretsiz sunucularla ilgili ilk açılış notunu okuyun: yabancılar işletir ve hangi siteleri açtığınızı görürler. **Anladım, bağlanın** düğmesine veya bunları atlamak için **Yalnızca başkalarının sunucuları olmadan** düğmesine basın.
5. **Bağlandınız** veya **Açık, sunucusuz** yazmasını bekleyin. Tarayıcı dışındaki uygulamalar için [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini açın. İşiniz bittiğinde **Bağlantıyı kes** düğmesine basın.

Ücretsiz sunucular yabancılara aittir: herkese açık sayfalar ve video için uygundur, parola, bankacılık veya iş belgeleri için değildir ([Ne kadar güvenli?](is-it-safe.tr.md)). Kaynak kodu AGPL-3.0-only lisansı altında açıktır.

## Windows SmartScreen neden yükleyici hakkında uyarıyor?

Windows derlemesinin henüz ücretli bir yayıncı imzası yoktur; bu yüzden SmartScreen gerçek dosya için bile “Bilinmeyen yayıncı” uyarısı gösterir. Önce indirme sayfasındaki SHA-256 sağlama toplamını kontrol edin ve Akıllı Uygulama Denetimi’ni (Smart App Control) veya antivirüs uyarılarını asla kapatmayın.

## Windows 7’de veya Smart App Control ile çalışıyor mu?

Proxy Workbench Windows 7’de çalışmaz; daha eski bir bilgisayar aynı ev ağındaki daha yeni bir bilgisayardan bağlantı paylaşabilir ([Windows 7 kılavuzu](windows-7.tr.md)). Smart App Control imzasız uygulamaları engeller; bu nedenle açık bırakın ve başka bir bilgisayar veya [Android telefon](phone-android.tr.md) kullanın.

## Yalnızca tek bir Windows programını VPN’den geçirebilir miyim?

Evet. **Tüm yöntemler ve ayarlar → Bağlantıdan geçecek siteleri seçin → Programlar** altında **Yalnızca bu programlar VPN üzerinden** seçeneğini seçin, programı ekleyin ve **Tüm bilgisayar, tüm programlar (VPN)** seçeneğini açın ([ayrıntılar](one-program.tr.md)).

## İşe yaramadıysa

- **Antivirüs `mihomo-` dosyasını siliyor.** Bu, uygulamayla birlikte gelen açık kaynaklı ağ yardımcısıdır. Antivirüsü kapatmak yerine [tam adımları](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) izleyin.
- **Yalnızca tarayıcı VPN’i kullanıyor.** [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini açın ve Windows izin iletişim kutusunu onaylayın.
- **Çökmeden sonra internet yok.** Proxy ayarlarınızı geri yüklemesi için Proxy Workbench’i yeniden açın veya [VPN sonrası interneti düzelt](fix-internet.tr.md) sayfasını okuyun.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
