---
layout: guide
lang: tr
title: "iPhone’da VPN’i otomatik başlatma: yabancı Wi-Fi ve seçili uygulamalar"
description: "Kestirmeler’de bir VPN düğmesi oluşturun; bir uygulamayı açtığınızda veya yabancı bir Wi-Fi ağına katıldığınızda bağlanın."
entrance: open
order: 14.1
---

# iPhone’da VPN’i otomatik başlatma: yabancı Wi-Fi ve seçili uygulamalar

[English](iphone-auto-vpn.md)

iPhone veya iPad’de [sing-box](iphone-auto-switch.tr.md) ya da [kendi IKEv2 profilinizi](iphone-built-in-vpn.tr.md) kurun. Bir kez bağlanın, VPN yapılandırmasına izin verin ve **Ayarlar → VPN** bölümünde göründüğünü kontrol edin. Wi-Fi proxy profili bir VPN bağlantısı oluşturmaz.

## Bağlanmak veya geçiş yapmak için bir düğme

1. **Kestirmeler** (Shortcuts) uygulamasını açın, **+** simgesine dokunun, “VPN” araması yapın ve **VPN’i Ayarla** (Set VPN) eylemini seçin. Bu sistem eylemi iOS 16.4 ve üzeri sürümlerde bulunur. **Bağlan** (Connect) seçeneğini ve kayıtlı VPN’i seçin. Otomatik başlatmalarda **Bağlan** kullanın ki kestirme ikinci kez çalıştığında VPN açık kalsın.
2. Kestirmeye “VPN’i Başlat” adını verin. Oynatma düğmesine dokunun ve **Ayarlar** bölümünden VPN durumunu kontrol edin. Uygulama listede görünmüyorsa uygulamayı açıp bağlantıyı bir kez başlatın. [Karing](https://apps.apple.com/app/id6472431552) kullanıyorsanız uygulamanın kendi eylemini **AÇIK** (ON) konumuna getirerek de kullanabilirsiniz.
3. Tek dokunuş için kestirmenin menüsünü açın ve **Ana Ekran’a Ekle** seçeneğini seçin. Elle açıp kapatmak için kestirmeyi çoğaltın ve **Bağlan** yerine **Değiştir** (Toggle) seçeneğini seçin. İkinci bir dokunuş bağlantıyı kesip gerçek adresinizi görünür kılabileceği için bu düğmeyi otomasyonlardan ayrı tutun.
4. Başka bir kayıtlı VPN’e geçmek için “VPN’i Başlat” kestirmesini çoğaltın ve diğer yapılandırmayı seçin. sing-box içinde sunucu değiştirmek için uygulamadan bir profil seçin. Otomatik profil sunucuları kendisi değiştirebilir.

## Bir uygulama açıldığında

1. **Kestirmeler → Otomasyon** yolunu açın, **+** simgesine dokunun, **Uygulama**’yı seçin ve bir ya da daha fazla uygulama belirleyin.
2. **Açıldığında** (Is Opened) seçeneğini ve sunuluyorsa **Hemen Çalıştır** (Run Immediately) seçeneğini seçin. **Sonraki**’ye dokunun ve “VPN’i Başlat” kestirmesini seçin. Boş bir otomasyon açılırsa **Kestirme Çalıştır** (Run Shortcut) eylemini ekleyip “VPN’i Başlat” kestirmesini seçin.
3. Kaydedin, seçtiğiniz bir uygulamayı açın ve **Ayarlar → VPN** bölümünü kontrol edin. Bu işlem VPN’i cihazın tamamı için başlatır. Bağlanması birkaç saniye sürebilir; ilk isteğin bile VPN üzerinden gitmesi gerekiyorsa uygulamayı açmadan önce bağlanın.

## Yabancı bir Wi-Fi ağına katılırken

1. **Kestirmeler → Otomasyon** yolunu açın, **+** simgesine dokunun, **Wi-Fi**’yi, ardından bir ağa katılma seçeneğini ve **Herhangi Bir Ağ** (Any Network) seçeneğini belirleyin. Varsa **Hemen Çalıştır** (Run Immediately) seçeneğini seçin.
2. **Yeni Boş Otomasyon** (New Blank Automation) seçeneğini açın ve **Ağ Ayrıntılarını Al** (Get Network Details) eylemini ekleyin. **Wi-Fi** ve **Ağ Adı** (Network Name) seçeneklerini belirleyin. Kestirmenin ağ adını okuyabilmesi için istendiğinde erişime izin verin.
3. **Eğer** (If) koşulunu ekleyin. **Ağ Adı**, ev Wi-Fi ağınızın tam adıysa **Bu Kestirmeyi Durdur** (Stop This Shortcut) eylemini kullanın. **Değilse** (Otherwise) altına **Kestirme Çalıştır** → “VPN’i Başlat” ekleyin ve kaydedin. Bu, evde mevcut bağlantıya dokunmaz. Evde de VPN istiyorsanız koşul eklemeden her Wi-Fi bağlantısında “VPN’i Başlat” kestirmesini çalıştırın.
4. Güvendiğiniz başka bir ağda deneyin. Bir ağ adı kopyalanabilir. **Herhangi Bir Ağ** seçeneği yoksa belirli ağları seçin veya ev ağınızdan ayrıldığınızda VPN’i başlatın. Eski iOS sürümlerinde her çalıştırmayı onaylamanız gerekebilir.

[Apple otomasyon tetikleyicileri kılavuzu](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios) · [İstek Üzerine Bağlan](https://support.apple.com/guide/platform-support/sup7e57396ba/web)

## Kapatmak için

**Kestirmeler → Otomasyon** bölümünü açın, kuralı seçip kapatın veya silmek için sola kaydırın. Bu işlem açık olan VPN’i kapatmaz. Normal internete dönmek için bağlantıyı uygulamadan veya **Ayarlar → VPN** bölümünden kesin. VPN kendi kendine yeniden bağlanıyorsa VPN ayarlarındaki **İstek Üzerine Bağlan** seçeneğini kontrol edin ya da [yapılandırmayı kaldırın](turn-off-vpn.tr.md).

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
