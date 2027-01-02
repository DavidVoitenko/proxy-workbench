---
layout: guide
lang: tr
title: "TV, oyun konsolu veya yönlendirici"
description: "VPN'i televizyona, PlayStation'a, Switch'e, Xbox'a, Apple TV'ye ya da tüm eve bağlayın."
entrance: open
order: 16
---

# TV, oyun konsolu veya yönlendirici

[English](tv-console-router.md)

Bir oyun konsoluna ya da TV'ye her zaman VPN yüklenemez. Proxy, web trafiğini VPN üzerinden geçiren telefonunuzun veya bilgisayarınızın adresidir. Bilgisayarınız, Android telefonunuz veya yönlendiriciniz yardımcı olabilir. Cihazınızı bulun.

| Cihaz | Çözüm | Bilgisayar açık kalmalı mı? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.tr.md), [Nintendo Switch ve Switch 2](nintendo-switch.tr.md), proxy ayarı bulunan bir TV | Android telefondan veya bilgisayardan bir adres ve bağlantı noktası | Evet (veya telefon) |
| [8’den eski bir Android telefon](#old-phone) | Bilgisayardan bir adres ve bağlantı noktası | Evet |
| [Android TV, Google TV, TV kutuları, Fire TV](android-tv.tr.md) | Uygulamamız doğrudan TV'de | Hayır |
| [Xbox (Series X, Series S, One)](xbox.tr.md) | Windows 11 24H2+ üzerinde tek düğmeyle geçici Wi-Fi, Windows mobil etkin noktası veya Ethernet kablosu, yönlendirici ya da [kablolu Linux ağ geçidi](home-gateway.tr.md) | Evet ya da yönlendirici / Linux |
| [Apple TV (tvOS)](apple-tv.tr.md) | Ücretsiz bir App Store uygulaması (tvOS 17+), [kablolu Linux ağ geçidi](home-gateway.tr.md), yönlendirici, AirPlay ile yansıtma veya HDMI | Hayır (uygulama/yönlendirici) / Linux |
| [Android olmayan TV'ler (Samsung, LG)](tv-samsung-lg.tr.md) | HDMI kablosu, tüm ekranı yansıtma, yönlendirici veya [kablolu Linux ağ geçidi](home-gateway.tr.md) (proxy yalnızca nadir modellerde) | Evet ya da yönlendirici / Linux |
| Evdeki tüm cihazlar | Yönlendirici ve kendi sunucunuz veya [kablolu Linux ağ geçidi](home-gateway.tr.md) | Hayır (yönlendirici) / Linux |

Cihaza göre kısa kılavuzlar: [PlayStation](playstation.tr.md) · [Nintendo Switch](nintendo-switch.tr.md) · [Xbox](xbox.tr.md) · [Apple TV](apple-tv.tr.md) · [Android TV, Fire TV, Apple TV, Samsung ve LG](android-tv.tr.md) · [Tüm ev için VPN](home-gateway.tr.md) · [Televizyonuma hangi yöntem uyar](tv-brands.tr.md) · [Fire TV Stick](fire-tv.tr.md) · [Samsung ve LG](tv-samsung-lg.tr.md).

## PlayStation, Nintendo Switch veya proxy ayarı bulunan TV (bilgisayardan)

1. Proxy Workbench'i açın ve soldan **İnternet**'i seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenli biçimde açın](../program/download-warnings.md#if-your-system-warns-about-a-download). **Bağlan**'a basın.
2. **Tüm yöntemler ve ayarlar → Telefon, TV, oyun konsolu veya yönlendirici bağlayın** seçeneğine, ardından **TV ve oyun konsolu** ve **Oyun konsolu veya proxy ayarı olan TV**'ye basın.
3. **Adresi ve bağlantı noktasını gösterin**'e basın. Bu sayfada **Adres** ve **Bağlantı noktası** görünür (genellikle bağlantı noktası `8888`, `8080` veya `3128`). Parolasız bir ortak Wi-Fi ağındaysanız, bu ağı yabancılarla paylaştığınız için uygulama önce onay ister.
4. Konsolda veya TV'de ağ ayarlarını açın, ev ağınızı seçin, proxy sunucusunu açıp bu adresle bağlantı noktasını girin. Kullanıcı adı ve parola alanlarını boş bırakın.
5. Konsolda internet kontrolünü başlatın. İlk seferinde başarısız olabilir. Bilgisayar cihazın size ait olup olmadığını sorar: **Evet, izin verin**'e basın.
6. Konsolda kontrolü bir kez daha başlatın.

Bilgisayarda, cihazın yanında **Bu bilgisayar üzerinden çalışıyor.** görünür. Aynı anda en fazla 8 cihaz kullanabilir. Aynı ev ağındaki erişim, yeniden başlatmadan sonra da kayıtlı kalır. Durdurmak için cihazın yanındaki **Kaldır**'ı veya **Tüm cihazlar için kapatın**'ı kullanın. Cihazlar yalnızca internete erişebilir; bilgisayarın kendisine veya ev ağınızın geri kalanına erişemez.

Mağaza, video ve indirmeler bilgisayar üzerinden geçer. Çevrimiçi oyunlar çoğunlukla proxy'yi atlar; bunun için yönlendirici gerekir. Bilgisayar kapalıyken konsoldaki proxy'yi de kapatın, yoksa internet bağlantısı olmaz.

<a id="old-phone"></a>

## 8’den eski bir Android telefon

1. Bilgisayarda **Adres** ve **Bağlantı noktası** bilgilerini almak için yukarıdaki 1–3. adımları izleyin.
2. Telefonda **Ayarlar → Wi-Fi** (veya **Ağ ve internet → Wi-Fi**) bölümünü açın. Ev Wi-Fi ağınıza basılı tutun veya ayarlar simgesine dokunun ve **Ağı değiştir**’i seçin.
3. **Gelişmiş seçenekler**’i açın, **Proxy** ayarını **El ile** yapın, bilgisayardaki **Adres** ve **Bağlantı noktası** bilgilerini girin ve **Kaydet**’e dokunun.
4. Telefonun tarayıcısında bir sayfa açın. İlk seferinde açılmayabilir. Bilgisayarda **Evet, izin verin**’e basın, ardından telefonda sayfayı yenileyin.

Bazı uygulamalar Wi-Fi proxy’sini yok sayar ve bilgisayarın dışından bağlanır. Bilgisayar kapalıyken veya evden çıktığınızda aynı Wi-Fi ayarlarında **Proxy** ayarını yeniden **Yok** yapın; yoksa telefon o ağda internete bağlanamaz.

## Android telefondan

Android TV, Google TV veya TV kutusunda Workbench VPN'i doğrudan TV'ye yükleyin. PlayStation, Switch, proxy menüsü olan başka bir TV veya aynı Wi-Fi ağına ya da telefonun erişim noktasına bağlı bir tablet için telefon VPN bağlantısını paylaşabilir ([normal erişim noktası neden VPN’i atlar](android-hotspot-vpn.tr.md)):

1. Telefonda Workbench VPN'i bir sunucu üzerinden bağlayın. Sunucusuz modda paylaşım yapılamaz.
2. Ana sayfada **VPN’i TV ile paylaş**’a dokunun (veya **Daha fazla → VPN’i paylaş** bölümünü açın) ve **Paylaşımı aç**'a dokunun. Sayfada **Adres** ve **Bağlantı noktası** görünür (genellikle bağlantı noktası `8899`).
3. TV'de, konsolda veya tablette ağ ayarlarını açın, aynı Wi-Fi ağına ya da erişim noktasına bağlanın, el ile proxy seçip bu adresi ve bağlantı noktasını girin. Kullanıcı adı ve parolayı boş bırakın.
4. Cihaz bağlanınca telefon bunun size ait olup olmadığını sorar. **Evet**'e dokunun. Cihaz **İzin verilen cihazlar** altında görünür ve yalnızca bu oturum boyunca izinli kalır.

TV veya konsolda proxy ayarıyla mağaza, video ve indirmeler telefon üzerinden geçer (yalnızca TCP). Çevrimiçi oyunlar ve cihaz proxy'sini yok sayan uygulamalar proxy'yi atlar. VPN veya Wi-Fi kesilince paylaşım otomatik durur. İstediğiniz zaman izin verilen bir cihazın yanındaki **Bağlantıyı kes**'e veya **Paylaşımı kapat**'a dokunabilirsiniz. Ardından internetin yeniden çalışması için TV ya da konsoldaki proxy'yi kapatın.

## Herhangi bir cihazla QR kodu üzerinden VPN paylaşma

1. Bir sunucu üzerinden çalışan VPN bağlantısının açık olduğu Android telefonda **VPN’i paylaş** bölümünü açıp paylaşımı başlatın. Telefon bir QR kodu ile yerel adresi ve bağlantı noktasını gösterir.
2. Diğer cihazı aynı Wi-Fi ağına veya telefonun erişim noktasına bağlayın.
3. Telefonda veya tablette kamerayı QR koda tutun. Bu cihaz için adımları ve adresle bağlantı noktasını kopyalayan düğmeleri içeren bir sayfa açılır. Bilgisayar, TV veya konsolda kamera yoktur: adresi ve bağlantı noktasını telefon ekranından yazın.
   - **iPhone ve iPad:** Sayfada gösterilen `/proxy.pac` adresini kullanarak **Ayarlar → Wi-Fi → i → Proxy’yi Yapılandır → Otomatik** adımlarını izleyin veya el ile proxy ayarlayın.
   - **Başka bir Android telefon:** Gerekirse Workbench VPN'i doğrudan ilk telefondan indirin, ardından bu telefonu sunucu olarak ekleyip bağlanmak için **Bunun üzerinden bağlan**'a dokunun. İlk telefonun bağlı olduğu sunucu UDP'yi destekliyorsa aramalar ve çevrimiçi oyunlar da ilk telefon üzerinden çalışır. El ile Wi-Fi proxy ayarlarının adımları da gösterilir.
   - **Windows, macOS ve Linux:** Sistem proxy ayarlarında otomatik yapılandırma betiğinin (`/proxy.pac`) adresini kullanın veya el ile proxy ayarlayın.
   - **ChromeOS, TV ve oyun konsolu tarayıcıları:** Adresi ve bağlantı noktasını el ile girin; kullanıcı adıyla parolayı boş bırakın.
4. Diğer cihaz proxy'yi gerçekten kullanınca ilk telefon cihazın size ait olup olmadığını sorar. Kurulum sayfasını veya `/proxy.pac`'i açmak bu soruyu tetiklemez. Bu oturum için bir kez **Evet**'e dokunun.

`/proxy.pac` dosyası, doğrudan bağlantıya düşmeden genel siteleri telefon üzerinden gönderir ve yalnızca ev ağı adreslerini doğrudan bırakır. Proxy üzerinden tarayıcılar, video ve indirmeler telefon üzerinden geçerken çoğu çevrimiçi oyun ve bazı uygulamalar proxy'yi yok sayıp doğrudan bağlanır. Workbench VPN yüklü başka bir Android telefon ise UDP destekleyen bir sunucuya bağlıyken aramalar ve oyunlar dahil tüm uygulamaları ilk telefon üzerinden gönderir. Paylaşım bitince internetin yeniden çalışması için diğer cihazdaki proxy'yi kapatın.

## Apple TV, Samsung, LG veya Xbox

- **Xbox (Series X|S, One):** Proxy ayarı yoktur. Windows 11 24H2+ üzerinde Proxy Workbench'teki **VPN’i Wi-Fi üzerinden paylaş** düğmesini (**TV ve oyun konsolu** altında, yönetici olarak çalıştırılır; konsolda elle DNS `1.1.1.1` / `1.0.0.1`), **Tüm bilgisayar** açıkken Windows mobil etkin noktasını, Windows internet bağlantısı paylaşımıyla Ethernet kablosunu veya yönlendiriciyi kullanın. Ayrıntılar için [Xbox](xbox.tr.md) kılavuzuna bakın.
- **Apple TV (tvOS):** Tüketici modellerinin Wi-Fi ayarlarında el ile proxy menüsü yoktur (yalnızca MDM üzerinden yapılandırma profilleri kullanılabilir). Ücretsiz App Store uygulamaları (tvOS 17+), Linux ev ağ geçidi, AirPlay ile yansıtma, HDMI veya yönlendirici için [VPN üzerinden Apple TV](apple-tv.tr.md) sayfasına bakın.
- **Samsung (Tizen) ve LG (webOS):** Tüketici modellerinde genellikle proxy menüsü yoktur (yalnızca IP ve DNS ayarları bulunur). Bilgisayarı HDMI kablosuyla bağlayıp tüm ekranı yansıtın.
- Video oynatıcısındaki yayın veya AirPlay düğmesi işe yaramaz: TV videoyu VPN dışından, doğrudan kendisi yükler. Bunun yerine tüm ekranı yansıtın (bazı ücretli hizmetler yansıtmayı yasaklar).

## Deneyimli kullanıcılar için: yönlendirici

Yönlendirici için [kendi sunucunuz](i-have-a-key.tr.md) gerekir. Ücretsiz sunucular sık sık durur; o zaman tüm ev internetsiz kalır. **Tüm yöntemler ve ayarlar → Telefon, TV, oyun konsolu veya yönlendirici bağlayın → Yönlendirici** bölümünde uygulama, WireGuard veya OpenClash kullanan yönlendirici için bir dosya hazırlar ve ne yapmanız gerektiğini anlatır.

## Çalışmadıysa

- **Telefon veya bilgisayar sormuyor.** Konsol aynı ev ağına bağlı olmalı. Misafir ağı cihazları birbirinden ayırır. Bilgisayarın güvenlik duvarı gelen bağlantılar için izin isterse izin verin.
- **Çalıştı ama sonra durdu.** Yönlendirici bilgisayara veya telefona başka bir adres vermiş ya da telefondaki paylaşım durmuş olabilir. Sayfada güncel adres görünür; konsola yeniden girin.
- **Durdurduktan sonra internet yok.** Konsol veya TV'nin ağ ayarlarında proxy'yi kapatın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
