---
layout: guide
lang: tr
title: "Android TV, Google TV, TV kutuları, Apple TV, Samsung ve LG"
description: "Uygulamayı Android TV, Google TV ve Fire TV'ye yükleyin. Apple TV, Samsung ve LG'de nelerin çalıştığını öğrenin."
entrance: open
order: 20
---

# Android TV, Google TV, TV kutuları, Apple TV, Samsung ve LG

[English](android-tv.md)

Android TV, Google TV, TV kutuları ve Fire TV'de (APK yüklenebilen modellerde) uygulamayı doğrudan TV'ye yükleyebilirsiniz. Android olmayan TV'lerde ve Apple TV'de, varsa yönlendirici, ekranın tamamını yansıtma, HDMI kablosu veya proxy ayarı kullanın.

Televizyonunuzda hangi sistemin olduğunu bilmiyor musunuz? [Televizyonuma hangi yöntem uyar](tv-brands.tr.md). Fire TV Stick için [Fire TV](fire-tv.tr.md) sayfasına bakın (Fire OS 7 veya daha yeni bir sürüm gerekir). Tizen ve webOS için [Samsung ve LG](tv-samsung-lg.tr.md) sayfasına bakın.

**İhtiyacınız olan düğme: Bağlan**

## Android TV, Google TV, TV kutusu veya Fire TV'de

Android 8 veya daha yeni bir sürüm gerekir ([Android 8 ve 9'da ne farklı](../phone/old-android.md)). `android-arm64.apk` dosyasını indirin. TV kabul etmezse `android-armv7.apk` dosyasını indirin. [Hangi dosyayı indireceğinizi öğrenin](../phone/personal-vpn-android.md#which-file-to-take).

### APK'yı TV'ye nasıl aktarabilirsiniz

- **Ev ağınızdaki bir bilgisayardan.** İki cihazı da aynı güvenilir ev ağına bağlayın. TV'deki Geliştirici seçeneklerinde ağ üzerinden hata ayıklamayı (daha yeni Android TV ve Google TV'de kablosuz hata ayıklamayı, Fire OS 7 veya üzeri Fire TV'de ADB Debugging'i) açın. Bilgisayarda Proxy Workbench'i açıp **Tüm yöntemler ve ayarlar → Telefon, TV, oyun konsolu veya yönlendirici bağlayın → TV ve oyun konsolu → Android TV, Google TV veya Fire TV → TV bul** yolunu izleyin. Arama ve aktarım, VPN dışında doğrudan yerel cihazlara yapılır. Eşleştirme koduyla kablosuz hata ayıklama, bilgisayarda kurulu Android Platform Tools (`adb`) kullanır. TV'nin adresini kontrol edin, **TV’ye yükle** düğmesine basın ve TV'de hata ayıklamayı onaylayın (yalnızca bu kez izin verin ve “Her zaman izin ver” seçeneğini kapalı bırakın). Bilgisayar, göndermeden önce APK'nın SHA-256 değerini ve imzasını kontrol eder. Kurulumdan sonra hata ayıklamayı kapatın ve bu bilgisayarı TV'deki eşleştirilmiş cihazlardan kaldırın.

- **TV'deki tarayıcı veya Downloader ile.** TV'de tarayıcıyı ya da Downloader uygulamasını açın, [indirme sayfasına](https://proxyworkbench.com/download.tr.html) gidin ve Android APK'sını indirin.
- **USB bellekle.** APK'yı bilgisayara indirin, USB belleğe kopyalayın, belleği TV'ye takın ve dosya yöneticisinde açın.
- **Android telefondan Wi-Fi ile paylaşarak.** Telefonda **Workbench VPN**'i açın, **Daha fazla → Uygulamayı paylaşın → GitHub açılmıyor mu? → Wi-Fi ile paylaş**'a dokunun. Aynı Wi-Fi ağındaki TV tarayıcısında veya Downloader'da telefonda gösterilen adresi açın, kodu girin ve internet bağlantısı olmasa bile APK'yı indirin.

### Kuruluma izin verin ve uzaktan kumandayla bağlanın

Menü adları sistem sürümüne göre biraz değişebilir.

- Android TV ve Google TV'de **Ayarlar → Sistem → Hakkında** bölümünü açın (eski Android TV'de: **Ayarlar → Cihaz Tercihleri → Hakkında**), **Android TV OS derlemesi** (veya **Derleme**) satırını seçin ve Geliştirici seçeneklerini açmak için Tamam düğmesine 7 kez basın. Ardından **Ayarlar → Uygulamalar → Güvenlik ve kısıtlamalar** (veya **Özel uygulama erişimi → Bilinmeyen uygulamaları yükle**) bölümünü açıp tarayıcıya, Downloader'a veya dosya yöneticisine izin verin.
- Fire TV'de **Ayarlar → My Fire TV** (veya **Cihaz ve Yazılım**) **→ Hakkında** bölümünü açın. **Geliştirici Seçenekleri**'ni açmak için cihaz adında Seç düğmesine 7 kez basın. Geri'ye basın, **Geliştirici Seçenekleri**'ni açın ve Downloader veya tarayıcınız için **Bilinmeyen Uygulamaları Yükle**'yi (veya **Bilinmeyen Kaynaklardan Uygulamalar**'ı) etkinleştirin.

1. APK'yı yükleyin ve TV'deki uygulama listesinden **Workbench VPN**'i açın.
2. Parlak çerçeve, odaktaki öğeyi gösterir. İlk olarak büyük **Bağlan** düğmesi seçilidir: **Tamam** düğmesine basın.
3. Ok tuşlarıyla **Anladım, bağlan** veya **Yabancıların sunucuları olmadan** seçeneğini belirleyin, ardından Android'in VPN izin isteğini onaylayın. Geri düğmesi önceki ekrana döner. Son satırın altına inmek, alttaki sekmelere götürür.
4. Kurulumdan sonra tarayıcı veya Downloader için bilinmeyen uygulamaları yükleme iznini kapatın.
5. TV yeniden başladıktan sonra VPN'i başlatmak için **Daha fazla → Otomatik aç** bölümünü açın ve Android ayarlarında **Her zaman açık VPN**'i etkinleştirin.

Uzaktan kumandayla:

- Bir satırın içindeki yıldız ve üç nokta gibi küçük düğmeler için satırda sağ ok tuşuna basın. Sol ok geri götürür.
- **Ülkeler** ve **Daha fazla** gibi uzun sayfalarda sol ok, herhangi bir satırdan doğrudan alttaki sekmelere götürür.
- Uzun metinleri, basılacak bir şey olmayan yerlerde bile aşağı ok tuşuyla kaydırabilirsiniz.
- **Bağlantılar.** TV'de tarayıcı yoksa telefonunuz için bir adres ve kod gösterilir.
- **Yazmadan kendi sunucunuz.** **Daha fazla → Kendi sunucum veya proxy → Telefonda yazın** yolunu açın. Telefonu aynı Wi-Fi ağına bağlayın, kodu tarayın, bağlantıyı veya satırı yapıştırın ve **Televizyona gönder** düğmesine basın. TV ne geldiğini gösterir ve kaydetmeden önce onayınızı ister. Metin Wi-Fi üzerinden şifrelenmeden gider, bu yüzden bunu yalnızca ev ağınızda yapın. Telefondaki sayfa, kod ekrandayken en fazla 15 dakika çalışır.

Uygulama doğrudan TV'de çalıştığında mağaza, video, indirmeler ve uygulamalar VPN üzerinden geçer. **Daha fazla → VPN kullanan uygulamalar** bölümünde kapattığınız uygulamalar doğrudan internete çıkar. Seçilen sunucu UDP trafiğine izin veriyorsa çevrimiçi oyunlar UDP üzerinden çalışır.

Uygulamayı yüklemek istemiyorsanız Android TV ve Google TV'de elle proxy ayarı da vardır: **Ayarlar → Ağ ve İnternet → Wi-Fi ağınız → Proxy ayarları → Manuel**. [TV, oyun konsolu veya yönlendirici](tv-console-router.tr.md) kılavuzunda anlatıldığı gibi telefondan veya bilgisayardan paylaşın. Ancak uygulamayı doğrudan yüklemek daha iyidir.

## Android olmayan TV'ler: Samsung, LG ve diğerleri

Ev tipi Samsung (Tizen) ve LG (webOS) TV'lerin çoğunda ağ menüsünde proxy ayarı yoktur, yalnızca IP ve DNS bulunur. Elle proxy ayarı yalnızca bazı eski veya ticari modellerde vardır.

- **Apple TV (tvOS).** Ev tipi Apple TV modellerinde Wi-Fi veya Ağ ayarları altında elle proxy menüsü yoktur (tvOS'te proxy'ler yalnızca MDM veya Apple Configurator yapılandırma profilleriyle ayarlanır). Ücretsiz bir App Store VPN uygulaması (tvOS 17 veya daha yenisi), ev ağ geçidi, yönlendirici, AirPlay ile ekranın tamamını yansıtma veya HDMI kablosu kullanın. Bkz. [VPN üzerinden Apple TV](apple-tv.tr.md).
- **TV'de proxy ayarı varsa.** VPN'i Android telefondan (**Daha fazla → VPN'i paylaş**) veya bilgisayardan (**Tüm yöntemler ve ayarlar → Telefon, TV, oyun konsolu veya yönlendirici bağlayın → TV ve oyun konsolu**) paylaşın. TV'nin proxy menüsüne adresi ve bağlantı noktasını girin, kullanıcı adı ile parola alanlarını boş bırakın ve **Evet**'e dokunun. Proxy üzerinden mağaza, video ve indirmeler geçer (yalnızca TCP). UDP kullanan çevrimiçi oyunlar ve TV proxy'sini kullanmayan uygulamalar bu bağlantıdan geçmez. Paylaşım durduğunda TV'nin yeniden internete bağlanabilmesi için TV'deki proxy'yi kapatın.
- **HDMI kablosu veya ekranın tamamını yansıtma.** Proxy Workbench çalıştıran bilgisayarı HDMI kablosuyla TV'ye bağlayın ve videoyu bilgisayarda açın. Video oynatıcıdaki yayın veya AirPlay düğmesi işe yaramaz, çünkü videoyu TV kendisi VPN'i kullanmadan yükler. Bunun yerine ekranın tamamını yansıtın (bazı ücretli hizmetler yansıtmayı yasaklar).
- **Linux'ta ev ağ geçidi.** Yönlendiriciye Ethernet kablosuyla bağlı, Docker kurulu ve sürekli açık bir Linux bilgisayarınız varsa yönlendiriciye dokunmadan [Tüm ev için VPN](home-gateway.tr.md) çalıştırabilir ve Samsung, LG veya Apple TV'ye yalnızca IP, Ağ Geçidi ve DNS girebilirsiniz.
- **Yönlendirici.** WireGuard veya OpenClash kullanan bir yönlendirici ve [kendi sunucunuz](i-have-a-key.tr.md), bilgisayar kapalıyken de çalışır. [TV, oyun konsolu veya yönlendirici](tv-console-router.tr.md) kılavuzuna bakın.

## İşe yaramadıysa

- **APK yüklenmiyor.** `android-armv7.apk` dosyasını deneyin ve cihazda Android 8 veya daha yeni bir sürüm olduğundan emin olun.
- **TV kutusunda Android VPN izin isteği görünmüyor.** Bazı TV kutuları bu iletişim penceresini kaldırır ve uygulama bunu bildirir. Bunun yerine HDMI kablosu veya yönlendirici kullanın.
- **Samsung, LG veya Apple TV'de proxy menüsü yok.** Tizen, webOS ve tvOS kullanan ev tipi modellerde bu normaldir. Yönlendirici, ekranın tamamını yansıtma veya HDMI kablosu kullanın.
- **Paylaşım durduktan sonra TV internetini kaybetti.** TV'nin ağ ayarlarında elle girilen proxy'yi kapatın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
