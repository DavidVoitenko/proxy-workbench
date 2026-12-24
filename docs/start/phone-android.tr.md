---
layout: guide
lang: tr
title: "Engelli siteleri Android telefonda açın"
description: "Tek bir uygulama yükleyip bir düğmeye basın. Bilgisayar veya hesap gerekmez."
entrance: open
order: 2
---

# Engelli siteleri Android telefonda açın

[English](phone-android.md)

Telefonlar için ücretsiz Workbench VPN uygulaması var. Bilgisayar veya hesap gerekmez. Android 10 ve sonraki sürümler içindir.

**Size gereken düğme: Bağlan**

## Ne yapmalısınız

1. Telefonunuzdan [indirme sayfasını](https://davidvoitenko.github.io/proxy-workbench/download.tr.html) açıp Android dosyasına, `.apk` uzantılı olana dokunun. Yalnızca bu sayfadan indirin, sohbetten gelen dosyaları kullanmayın.
2. Dosyayı açın. Android, tarayıcınızın uygulama yüklemesine izin verip vermeyeceğini sorar. İzin verin ve **Yükle** düğmesine dokunun.
3. **Workbench VPN** uygulamasını açın, **Başla**, ardından **Bağlan** ve **Anladım, bağlan** seçeneklerine dokunun. Ücretsiz sunucuları kullanmadan devam etmek için **Yabancıların sunucuları olmadan** seçeneğine dokunun.
4. Android, uygulamanın trafiğinizi izleyebileceği konusunda uyarır. Her VPN uygulaması için bu uyarı çıkar; çünkü tüm trafik uygulamadan geçer. Ücretsiz sunucu sahibi açtığınız siteleri görebilir. Sizin için uygunsa kabul edin.
5. **Bağlandı** yazısını görünce daha önce açılmayan siteyi açın.

<img src="../assets/screenshots/open/android-on.webp" alt="Telefonda Workbench VPN: Bağlandı yazısı, ülke ve hız" width="260">

**Bilmeniz gereken bir şey var.** Ücretsiz sunucular başkalarına aittir. Sunucu sahibi hangi siteleri açtığınızı görebilir. Site gezmek ve video izlemek için kullanılabilir; parola ve banka işlemlerinde kullanmayın. Uygulama sunucusuz bir yol kullandığında internet sağlayıcınız da hangi siteleri açtığınızı görür.

## Uygulamada başka neler yapabilirsiniz

<p><img src="../assets/screenshots/open/android-countries.webp" alt="Ülkeler sayfası: En hızlı seçeneği ve liste, çubuklar her ülkenin ne kadar hızlı yanıt verdiğini gösteriyor" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="Kendi sunucum veya proxy'm sayfası ve Denetle ve bağlan düğmesi" width="260"></p>

- **Başka ülke seçin.** Alttaki **Ülkeler** düğmesine dokunup ülke seçin. Başlangıçta **En hızlı** seçilidir. [Daha fazla bilgi](choose-country.tr.md)
- **Ne için.** Ana sayfada ülkenin altındaki **Ne için: her şey** seçeneğine dokunup **Her şey**, **Video** (önce daha yüksek indirme hızına ve daha uzun ömürlü sunuculara bakar), **Aramalar** (UDP geçişi, düşük ve dengeli gecikme), **Oyunlar** (en düşük gecikme ve UDP) veya **Yapay zekâ** (**Yapay zekâ servisleri için** bölümündeki hizmetleri yeniden kullanır) seçeneklerinden birini seçin. Kısa bir denetim en iyi adayları karşılaştırır; video indirmeleri en fazla 1 MB olur ve siz dokunana kadar mobil veride otomatik olarak atlanır. Seçiminiz kaydedilir ve uygulama sunucuyu değiştirirken korunur; koruma zayıflatılmaz ve ülke değiştirilmez. Uygun bir seçenek bulunamazsa normal şekilde bağlanır ve bunu bildirir.
- **Bu sunucu iyi mi?** **Daha fazla → Hız ve adres** seçeneğine, ardından **Denetle** düğmesine dokunun. [Bu ifadelerin anlamı](check-connection.tr.md)
- **Bu sunucudan neler açılıyor?** **Daha fazla**, ardından **Açılanlar** seçeneğine dokunun. Uygulama YouTube, Telegram, Instagram, yapay zekâ hizmetleri ve diğerlerini denetler. Açılmayan birine dokunun; uygulama onu açan bir sunucu arar.
- **Koruma.** **Daha fazla**, ardından **Koruma** seçeneğine dokunun. **Standart** (tek sunucu), **Mühürlü** (arkasında Cloudflare WARP bulunan sunucu; böylece sunucu sahibi sitelerinizi, Cloudflare da adresinizi görmez) veya **Çift** (iki ülkede iki sunucu) seçeneklerinden birini seçin. [Daha fazla bilgi](../vpn/double-protection.md)
- **Yalnızca izin verilen sitelerin açıldığı ağlar.** **Daha fazla**, ardından **Kısıtlı ağlar** seçeneğine dokunun. Böyle bir ağda olup olmadığınızı ve yedek sunucuların hazır olup olmadığını görürsünüz. [Daha fazla bilgi](allowed-sites-only.tr.md)
- **TV veya konsolla paylaşın.** PlayStation, Switch ya da proxy menüsü olan bir TV ile telefonun VPN’ini Wi-Fi veya erişim noktanız üzerinden paylaşmak için **Daha fazla**, ardından **VPN’i paylaş** seçeneğine dokunun. [Daha fazla bilgi](tv-console-router.tr.md)
- **Bankayı VPN dışında bırakın.** **Daha fazla**, ardından **VPN kullanan uygulamalar** seçeneğine dokunup listedeki bankanın anahtarını kapatın.
- **Oyunlar ve aramalar.** **Daha fazla**, ardından **Oyunlar ve aramalar** seçeneğine dokunun. Aramalar ve oyunlar için sunucu yanıt süresini ve paket kaybını görebilir, gecikmesi daha düşük ve paket kaybı daha az olan bir sunucu arayabilir ve yalnızca seçtiğiniz oyunun VPN kullanmasını sağlayabilirsiniz. VPN ping değerini nadiren düşürür; oyun veya sunucuları engellendiğinde yardımcı olur.
- **Kendi proxy'niz.** **Daha fazla**, ardından **Kendi sunucum veya proxy** seçeneğine dokunun. Satıcının gönderdiği satırı yapıştırıp **Denetle ve bağlan** düğmesine dokunun. [Daha fazla bilgi](own-proxy.tr.md)
- **ChatGPT ve diğer yapay zekâ hizmetleri.** **Daha fazla**, ardından **Yapay zekâ servisleri için** seçeneğine dokunun. İhtiyacınız olanları seçin; uygulama hepsinin kabul ettiği bir sunucu bulur. [Daha fazla bilgi](ai-services.tr.md)
- **Otomatik açın.** **Daha fazla**, ardından **Otomatik aç** seçeneğine dokunun. Sayfada Android ayarlarında yapmanız gereken üç adım gösterilir.
- **Yabancı Wi-Fi’de açın.** **Daha fazla → Otomatik aç → Yabancı Wi-Fi’de aç** bölümünde (varsayılan olarak kapalı) VPN, **Burası evim** olarak işaretlenmeyen tüm Wi-Fi ağlarında son ülke, koruma ve site seçimlerinizle kendiliğinden bağlanır. Mobil ağlar için ayrı bir anahtar vardır. Ağlar konum izni veya Wi-Fi adları olmadan tanınır; yönlendiricinizi değiştirirseniz **Burası evim** seçeneğini yeniden işaretleyin. Elle kapattığınız VPN, ağ değişene kadar kapalı kalır. Oturum açma sayfası olan Wi-Fi’de oturum açana kadar bekler. Uygulama kapalıyken Android’in her zaman açık VPN ayarı daha güvenilirdir; pil kısıtlamaları yoksa uygulama arka planda da başlayabilir. Android bunu engellerse tek bir **Bağlan** düğmesi içeren bildirim görünür.
- **Duraklatma ve otomatik kapatma.** Bağlıyken VPN’i 5 dakika, 15 dakika veya 1 saat kapatıp otomatik geri açmak için **Duraklat** seçeneğine dokunun. Ya da **Bir saat sonra kapat** seçeneğini belirleyin.
- **Bildirim düğmeleri.** Bağlıyken bildirimde **Bağlantıyı kes**, **Başka sunucu** ve **Duraklat** (15 dakika) seçenekleri bulunur. Telefon kilitliyken **Bağlantıyı kes** ve **Duraklat** için PIN veya parmak izi gerekir (Android 12 ve sonraki sürümlerde).
- **Ana ekran bileşeni.** Durumu görmek ve VPN’i açıp kapatmak için **Daha fazla → Otomatik aç → Ana ekrana düğme ekleyin** yolundan 2x1 düğmeyi ekleyin.
- **Son kullanılan ülkeler.** Ana sayfada son üç ülkenin bayraklarından birine dokunarak oraya bağlanın. Bayrağı kaldırmak için üzerine basılı tutun.
- **Uygulamayı yakındaki biriyle paylaşın.** **Daha fazla**, ardından **Uygulamayı paylaşın** seçeneğine dokunun. Diğer telefonun kodu kullanabilmesi için internet gerekir. İnternet yoksa aynı sayfada **GitHub açılmıyor mu?** seçeneğine dokunun, ardından **Wi-Fi ile paylaş** veya **Dosya olarak gönder** seçeneğine dokunun.
- **Başka telefona aktarın.** **Daha fazla**, ardından **Başka telefona aktar** seçeneğine dokunun (veya yeni kurulumun ilk sayfasında **Bu uygulama zaten var** seçeneğine). Aşağıya bakın.
- **Adresinizi her zaman gizleyin.** **Daha fazla → Deneyimli kullanıcılar için → VPN kullanan siteler** yolunu izleyip **Adresimi her zaman gizle** ayarını açın. Siteler yalnızca sunucu üzerinden açılır. Android uygulamayı kendi kendine kapatırsa siteler adresinizi yeniden görür. Android VPN ayarlarındaki **VPN olmadan bağlantıları engelle** seçeneği bunu önler.
- **Her şey yolunda mı.** Telefonu, ağı ve uygulamayı tek dokunuşla denetlemek ve özel raporu kopyalamak için **Daha fazla → Yardım → Her şey yolunda mı** yolunu izleyin. [Daha fazla bilgi](it-does-not-work.tr.md)
- **Yeni sürümleri alın.** Uygulama kendini günceller. Bazen Android onayınızı ister. Tüm güncelleme bilgileri **Daha fazla → Deneyimli kullanıcılar için → Güncelleme** bölümündedir (güncelleme hazır olduğunda **Daha fazla → Güncelleme** altında da görünür).
- **Başka bir uygulama için ücretsiz proxy'ler.** **Daha fazla**, ardından **Ücretsiz proxy’ler** seçeneğine dokunun. [Daha fazla bilgi](find-free-proxies.tr.md#android-telefonda)
- **Dikkat çekmeyen bir uygulama.** **Daha fazla → Dikkat çekmeyen bir uygulama** bölümünde ana ekranda nötr bir simge ve ad (Hesap Makinesi, Notlar, Hava Durumu veya Saat) seçebilir; telefonunuzun PIN’i, deseni, parmak izi veya yüzüyle kilidi açabilir ya da kayıtlı verileri silip uygulamayı kapatmak için **Her şeyi sil** seçeneğine dokunabilirsiniz. Android, gerçek adı Android ayarlarında, VPN bağlıyken durum çubuğunda VPN simgesini ve sistemin zorunlu tuttuğu bildirimi göstermeye devam eder.
- **Diliniz.** Uygulama 24 dili destekler ve telefonun dilini kullanır. **Daha fazla → Dil ve tema** yalnızca uygulamanın dilini değiştirir.

**Yükleme sonrası.** 2. adımda verdiğiniz izni geri alın: telefon ayarlarında “bilinmeyen uygulamalar” diye arayın, tarayıcınızı seçip izni kapatın.

**Uygulamanın yapabilecekleri.** Kamera: yalnızca kod taramak için, Android önce sorar. Telefon kilidi: yalnızca uygulama kilidini açtığınızda. Uygulama yükleme: yalnızca kendi güncellemeleri için. Kişilere, konuma, dosyalara veya mesajlara erişim istemez.

## Başka telefona aktarın

Tek adımda kendi sunucularınız ve adları, seçtiğiniz ülke ve koruma düzeyi, yıldızlı ve gizli sunucular, uygulama ve site kuralları, otomatik sunucu değiştirme ayarı, dil ve tema aktarılır. Herkese açık listeler, denetim sonuçları, günlükler ve cihaz kayıtları (Cloudflare dahil) eski telefonda kalır.

1. Eski telefonda **Daha fazla → Başka telefona aktar** bölümünü açın (**Daha fazla → Yardım** altında da bulunur), **Bu telefondan gönder** seçeneğine dokunun ve **Ekrandaki kod**, **Dosya** veya **İnternet olmadan Wi-Fi üzerinden** seçeneklerinden birini seçin. Uygulama tek kullanımlık bir ifade oluşturur ve bunu yalnızca bir kez gösterir.
2. Yeni telefonda ilk sayfadaki **Bu uygulama zaten var** seçeneğine dokunun (veya **Daha fazla → Başka telefona aktar → Bu telefona aktar** yolunu izleyin), ardından kodu tarayın ya da dosyayı açıp ifadeyi girin.
3. Aktarılacakları okuyun, sonra **Bu telefondaki her şeyi değiştir** veya **Mevcut olanlara ekle** seçeneklerinden birini seçin. Aktarımın ardından bağlantı kendiliğinden kurulmaz.

Dosyayı asla ifadeyle birlikte göndermeyin. Eski bir telefon uygulaması daha yeni aktarım kodlarını nazikçe reddeder. Aynı `.pwopen` dosyası bilgisayar programında da açılabilir: kendi sunucularınızı içe aktarır, telefon ayarlarını hata vermeden dışarıda bırakır.

<a id="işe-yaramadıysa"></a>
## İşe yaramadıysa

- **Telefon dosya konusunda uyarıyor.** Mağaza dışından yüklenen uygulamalarda “Bilinmeyen geliştirici” uyarısı olağandır. Telefon virüs olduğunu söyler veya uygulamayı zararlı olarak işaretlerse durun; korumayı kapatmayın.
- **Dosya yüklenmiyor.** Ayarlarda **Telefon hakkında** bölümünden Android 10 veya daha yenisi olduğunu denetleyin.
- **“Henüz bağlanamadık”.** **Yeniden deneyin** düğmesine dokunun. **Başka ağ seç** düğmesi varsa ona da dokunup deneyin.
- **Bir site açılmıyor.** **Daha fazla**, ardından **Bir site açılmıyor mu?** seçeneğine dokunup adresi yazın.
- **Başka bir VPN açık.** Android aynı anda yalnızca bir VPN'e izin verir. Diğer VPN'i kapatın.
- **Yalnızca bankalar gibi birkaç site açılıyor.** [Yalnızca izin verilen siteler açılıyor](allowed-sites-only.tr.md) sayfasını okuyun.

## Deneyimli kullanıcılar için

- **Adresi otomatik değiştirin.** **Daha fazla → Deneyimli kullanıcılar için → Adresi otomatik değiştir** bölümünde 10, 30 veya 60 dakikada bir seçin. Uygulama bağlantının yanında başka bir sunucu arar ve yalnızca çalıştığında geçiş yapar.
- **Kendi sunucunuz.** **Daha fazla → Kendi sunucum veya proxy** alanına `vless://…` gibi bağlantıları da yapıştırabilirsiniz. [Kendi sunucunuz](i-have-a-key.tr.md)
- **Sunucularınızı bilgisayardan aktarın.** Bilgisayarda **Tüm yöntemler ve ayarlar**, ardından **Telefon, TV, oyun konsolu veya yönlendirici bağlayın** seçeneğine basıp **Android**'i seçin ve kamerayı koda tutun; bu kod uygulamayı getirir. **Uygulama kuruldu** düğmesine basın. Sunucularınızın olduğu sonraki kodu uygulamanın içinden tarayın: **Daha fazla → Kendi sunucum veya proxy → QR kodu tara**.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [proje desteğine](https://github.com/DavidVoitenko/proxy-workbench/discussions) yazın.
