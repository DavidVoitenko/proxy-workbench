---
layout: guide
lang: tr
title: "iPhone’da VPN’i otomatik başlatma: yabancı Wi-Fi ve seçili uygulamalar"
description: "iPhone’da Kestirmeler ve İstek Üzerine Bağlan ile VPN’in otomatik nasıl açılacağı ve yapılandırma profili oluşturucumuzun neleri desteklediği."
entrance: open
order: 14.1
---

# iPhone’da VPN’i otomatik başlatma: yabancı Wi-Fi ve seçili uygulamalar

[English](iphone-auto-vpn.md)

Bilgisayar olmadan, Apple’ın **Kestirmeler** (Shortcuts) uygulamasını ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) ve [Karing](https://apps.apple.com/app/id6472431552)’i kullanarak seçili bir uygulamayı açtığınızda veya ev Wi-Fi ağından ayrıldığınızda iPhone’unuz VPN’i otomatik açabilir. VPN’i sürekli açık tutmak için iOS **İstek Üzerine Bağlan** (Connect On Demand) özelliğini kullanın ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).

## Seçili bir uygulamayla

Hiddify’da tüneli uygulama dışından başlatan bir Kestirmeler işlemi yoktur; bu yüzden **Karing** kullanın. iOS’un VPN yapılandırmasını kaydetmesi için önce Karing içinde bir kez elle bağlanın.

1. **Kestirmeler**’i açın ve **Otomasyon** sekmesine gidin.
2. **+** simgesine dokunun ve **Uygulama**’yı seçin.
3. İstediğiniz uygulamayı seçin, **Açıldığında** (Is Opened) seçeneğini bırakın, **Hemen Çalıştır** (Run Immediately) seçeneğini seçin ve **Sonraki**’ye dokunun.
4. **Yeni Boş Otomasyon** (New Blank Automation) seçeneğine dokunun, **Karing** arayın, VPN anahtarlama eylemini ekleyin ve **AÇIK** (ON) ayarını açın.
5. **Bitti**’ye dokunun. Uygulamayı kapattığınızda VPN’i kapatmak için **Kapatıldığında** (Is Closed) ve anahtar kapalı olacak şekilde ikinci bir otomasyon oluşturun.

Bazı iOS sürümlerinde Karing’in Kestirmeler anahtarı durumu güncellemeyebilir: böyle olursa doğrudan Karing içindeki kalkana dokunun.

## Yabancı bir Wi-Fi’de

Kestirmeler herhangi bir bilinmeyen Wi-Fi yerine adı verilen ağlarda tetiklenir; bu yüzden ev ağınızı hedefleyin:

1. **Kestirmeler**’de **Otomasyon → + → Wi-Fi** yolunu açın ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)).
2. Ev ağınızı seçin, bağlantının kesilmesi seçeneğini belirleyin, **Hemen Çalıştır**’ı seçin ve VPN’i açmak için **Karing** eylemini ekleyin.
3. Ev ağınıza katıldığınızda **Karing**’i kapatan ikinci bir otomasyon oluşturun.

VPN’i her zaman bağlı tutmak için **Ayarlar → VPN** bölümünü açın, **Karing** yanındaki “i” simgesine dokunun ve **İstek Üzerine Bağlan** seçeneğini (veya Karing içinde **Always keep connected** ayarını) açın.

VPN kendi kendine açılıp duruyorsa ve bunu kapatmak istiyorsanız [Herhangi bir VPN nasıl kapatılır veya kaldırılır](turn-off-vpn.tr.md) rehberine bakın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
