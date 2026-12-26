---
layout: guide
lang: tr
title: "iPhone’da tek bir uygulama için VPN’i kapatma"
description: "iOS’un genellikle tek bir uygulamayı VPN dışına çıkarmanıza neden izin vermediği ve iPhone’daki pratik geçici çözümler."
entrance: open
order: 14.4
---

# iPhone’da tek bir uygulama için VPN’i kapatma

[English](iphone-exclude-app.md)

iOS, normal bir VPN uygulamasının başka bir uygulamayı ada göre hariç tutmasına genellikle izin vermez. Apple, uygulama bazlı VPN (Per-App VPN) kurallarını bir kuruluş tarafından MDM ile yönetilen cihazlarla sınırlar ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)). Bu nedenle ne [Hiddify](https://apps.apple.com/app/id6596777532) ne de [Karing](https://apps.apple.com/app/id6472431552) uygulamasında Android’deki gibi bir uygulama hariç tutma listesi vardır.

## Bunun yerine ne kullanabilirsiniz

### 1. Site adına (alan adına) göre kural

Bir hizmet VPN’i reddediyorsa alan adını (örneğin bankanızın alan adını) [Karing](https://apps.apple.com/app/id6472431552) veya [Streisand](https://apps.apple.com/app/id6450534064) içindeki doğrudan yönlendirme kurallarına ekleyin. O alan adına giden istekler doğrudan gider, diğer trafik VPN içinde kalır.

### 2. O uygulama açıkken VPN’i kapatın

Apple’ın **Kestirmeler** (Shortcuts) uygulamasıyla ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) ve **Karing** ile iki otomasyon oluşturun:

1. **Otomasyon → + → Uygulama**: uygulamayı seçin, **Açıldığında** (Is Opened) seçeneğini seçin, **Hemen Çalıştır** (Run Immediately) seçeneğini seçin ve VPN’i kapatmak için **Karing** eylemini ekleyin.
2. **Kapatıldığında** (Is Closed) seçeneğiyle **Karing**’i yeniden açan ikinci bir otomasyon oluşturun.

Tüm adımlar için [iPhone’da VPN’i otomatik başlatma](iphone-auto-vpn.tr.md) rehberine bakın. O uygulama açıkken tüm iPhone trafiğinin VPN olmadan doğrudan gittiğini unutmayın.

### 3. Uygulama içindeki bölgesel kurallar

Kurulum sırasında bulunduğunuz ülkeyi seçin: [Hiddify](https://apps.apple.com/app/id6596777532)’da **Bölge** (Region) veya [Karing](https://apps.apple.com/app/id6472431552)’de **Ülke veya Bölge** (Country Or Region). Bu ayar, kendi listenizi oluşturmadan birçok yerel siteyi otomatik olarak doğrudan yönlendirir.

### 4. Evdeki bir bilgisayar üzerinden

iPhone’unuz Proxy Workbench’e **Uygulamasız, bu Wi‑Fi üzerinden** yöntemiyle bağlandığında ([rehber](phone-iphone.tr.md#2-uygulamasız-bu-wi-fide)) bilgisayarda **Tüm yöntemler ve ayarlar → Bağlantıdan geçecek siteleri seçin → Şunlar dışında hepsi** yolunu açın, alan adlarını ekleyin ve **Kaydet** düğmesine basın.

Android ve masaüstü bilgisayarlarda tek bir uygulamayı ada göre hariç tutmak doğrudan çalışır ([VPN üzerinden tek program](one-program.tr.md)).

## Aklınızda bulunsun

Doğrudan giden her site veya uygulama gerçek IP adresinizi görür ve internet sağlayıcınız bu siteyi açtığınızı görür. Bankacılık, parolalar ve ödemeler için doğrudan bağlanmak genellikle yabancıların işlettiği ücretsiz sunucuları kullanmaktan daha güvenlidir.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
