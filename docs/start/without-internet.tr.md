---
layout: guide
lang: tr
title: "Uygulamayı internet olmadan paylaşın"
description: "Uygulamayı ve sunucuları USB bellek, Bluetooth veya aynı Wi-Fi üzerinden verin. Dört sistem için imzalı bir dosyayı doğrulayın."
entrance: open
order: 15
---

# Uygulamayı internet olmadan paylaşın

[English](without-internet.md)

Diğer kişi indirme sayfasını açamıyor. Uygulamayı ve çalışan sunucuları kendiniz verin.

> **Uygulamayı size biri mi veriyor?** Yalnızca tanıdığınız birinden alın. Yabancıdan gelen bir program cihazınızda her şeyi yapabilir.

**İhtiyacınız olan düğme: Uygulamayı paylaşın**

Seçtiğiniz ülke, kurulum dosyaları, iPhone profilleri ve kısa not içeren tek tıkla hazırlanan bir yolculuk paketi için [Yolculuğa çıkmadan önce hazırlanın](before-a-trip.tr.md) sayfasına bakın.

## Dört sistem için tek dosya

Bir `.pwpack` dosyası Windows, Mac, Linux ve Android kurulum dosyalarını ve proje tarafından kontrol edilen herkese açık sunucu listesini taşır. Herkes bu dosyayı USB, Bluetooth veya yerel ağ üzerinden kopyalayabilir. İnternet olmadan doğrulayabilirsiniz. VPN için yine de çalışan bir internet bağlantısı gerekir.

4.8.0 sürümünden sonraki güncellemeden itibaren proje, imzalı başlangıcı (`one/head`) ve sunucu listesini (`one/fresh.txt`) `spare` dalında yayınlar. GitHub’a erişebilen herkes `python -m proxy_workbench.delivery.offline_pack make --output proxy-workbench.pwpack --allow-network` komutuyla tam `.pwpack` dosyasını oluşturabilir (veya bir [seyahat kiti](before-a-trip.tr.md) hazırlayabilir). 4.8.0 ve sonrası standart sürümlerde projenin güncelleme doğrulama anahtarı yerleşiktir; `--public-key-file publisher.pub` yalnızca kendi anahtarınız için gerekir. Bilinmeyen bir dosyayla birlikte gelen anahtarı veya doğrulama aracını asla kullanmayın.

1. Dosyayı bilgisayara kopyalayın. Bu komutlarda dosya adı olarak `one.pwpack` kullanılır. Dosyayı başkasına vermeden önce imzaları, son kullanma tarihini ve SHA-256 sağlama toplamlarını kontrol edin.

   ```sh
   python -m proxy_workbench.delivery.offline_pack verify one.pwpack --public-key-file publisher.pub
   ```

2. `"ok": true` çıktısına bakın. `bytes` alanı toplam boyutu gösterir. Doğru işlemci için `files` içindeki adları kontrol edin. Kurulum dosyalarını `apps` adlı yeni bir klasöre kaydetmek için şu komutu çalıştırın:

   ```sh
   python -m proxy_workbench.delivery.offline_pack unpack one.pwpack --public-key-file publisher.pub --output apps
   ```

   Hiçbir şey kendiliğinden başlamaz. [Uygun dosyayı güvenle açın](../program/download-warnings.md#step-3-open-the-file). Android için uygun APK dosyasını telefona kopyalayın.

3. İnternet geri geldiğinde sunucuları alıcı bilgisayarda test edebilirsiniz. Bunun için Workbench ağ bileşeni gerekir.

   **Kontroller Workbench VPN'inin dışında çalışır.** Herkese açık sunucular adresinizi görebilir. Yalnızca kabul ediyorsanız şu komutu çalıştırın:

   ```sh
   python -m proxy_workbench.delivery.offline_pack check-servers one.pwpack --public-key-file publisher.pub --allow-network
   ```

   Yalnızca burada yanıt veren sunucular herkese açık yedeğe eklenebilir. Uygulama bu profili kullanıyorsa veya koruma kuralları kontrolleri engelliyorsa komut durur. Korumanızı açık tutun.

Dosya, proje sunucu listesini imzaladıktan üç gün sonra geçerliliğini yitirir. Kontrol başarısız olursa saatinizi kontrol edin ve güncel bir dosya isteyin. Daha yeni sürümleri ve listeleri hatırlaması için her seferinde aynı Workbench profilini kullanın.

### Dosyayı siz hazırlıyorsanız veya GitHub açılmıyorsa

Yayıncı, aynı sürümün kurulum dosyalarını, o sürümün `SHA256SUMS` dosyasını ve imzalı `fresh.txt` dosyasını tek bir klasöre koyar. Kaynak klasöründe seçenekleri görmek için `python packaging/offline_pack.py --help` komutunu çalıştırın. Sürüm numarasını ve ayrıca doğrulanmış `SHA256SUMS` SHA-256 değerini verin. İmzalamadan önce tam boyutu görmek için `--output` seçeneğini çıkarın. Yalnızca yayıncının imzalaması gerekir; herkes aynı dosyayı başkasına iletebilir.

İsteğe bağlı `fetch-list` ve `fetch-update` komutları, Workbench VPN'inin dışından indirme yapmak için `--allow-network` gerektirir. Örneğin geçerli klasöre yeni bir imzalı liste almak için şu komutu çalıştırın:

```sh
python -m proxy_workbench.delivery.offline_pack fetch-list --output fresh.txt --allow-network --allow-backup
```

`--allow-backup` ile komut önce GitHub'ı, ardından proje tarafından ayarlanmış yedek adresleri dener. Başarılı geçişi bir saat boyunca korur. `--mirror https://…` ile kendi adresinizi de verebilirsiniz (bu, `--allow-backup` seçeneğini de etkinleştirir). Yalnızca GitHub için seçeneği çıkarın. Hiç yedek adres ayarlanmamışsa yalnızca GitHub kullanılabilir. Geçersiz bir imza indirmeyi durdurur. Windows ve Mac için `python -m proxy_workbench.delivery.offline_pack fetch-update --help`, imzalı güncelleme kaydetme seçeneklerini listeler. Sürüm numarasına ve ayrıca doğrulanmış `updates.json` SHA-256 değerine ihtiyacınız vardır.

### Masaüstü ve Android'de yedek konumlar

Hiçbir ayar yapılmadan uygulama sunucu listelerini GitHub’dan, yanıt vermediğinde jsDelivr ve diğer sitelerdeki kopyalarından okur. Güncellemeler varsayılan olarak yalnızca GitHub’dan gelir. Yedek indirme yerleri güncellemeler için `raw.githubusercontent.com`, `cdn.jsdelivr.net` ve kendi HTTPS adresinizi; sunucu listeleri için `proxyworkbench.com` ve kendi adresinizi ekler.

4.8.0 sürümünden sonraki güncellemeden itibaren GitHub yanıt vermediğinde uygulama yeni sürümü bu yedek yerlerde de arar. Bu adreslerde projenin ayrı güncelleme anahtarıyla (sunucu listesi anahtarından bağımsız) imzalanmış kısa bir not bulunur. Notta en yeni sürüm, her dosyanın ve parçanın özeti ve geri çekilen sürümler yer alır. Uygulama yalnızca bu nota güvenir; eski veya geri çekilmiş bir sürümü asla önermez. Bu yerler de engelliyse dosyayı GitHub’a erişebilen birinden isteyin veya [Wi-Fi üzerinden](#aynı-odadasınız-wi-fi-ile) ya da [USB bellekle](#usb-bellekle-götürün) aktarın.

- **Bilgisayarda:** **Nasıl çalışır → Güncellemeler → Yedek indirme yerleri** bölümünü açın, anahtarı açın ve isterseniz kendi HTTPS adresinizi girin. Başka bir adresten gelen listelerimiz yalnızca imzamızla kabul edilir. Bir güncelleme yalnızca projenin imzası ve doğru SHA-256 değeriyle kabul edilir. Büyük dosyalar doğrulanmış parçalar hâlinde gelir ve kesilen indirme sonraki parçadan devam eder. **Tanılama**, son listenin ve güncellemenin kaynağını gösterir (kendi adresiniz tanılama paketine asla yazılmaz).
- **Android'de:** **Daha fazla → Deneyimli kullanıcılar için → Güncelleme → Ayrıntılar → Yedek indirme konumları** yolunu açın. Uygulama projenin konumlarına yalnızca GitHub yanıt vermediğinde veya GitHub yeni sürüm adı verip dosyasını vermediğinde başvurur. Kendi adresinize her kontrolde başvurur. Başvurduğu konum IP adresinizi görür. Bir dosya yalnızca uygulamamızın imzası varsa kabul edilir. Son sunucu listelerinin ve güncellemelerin kaynağı **Her şey yolunda mı** ekranında ve düz metin raporunda (kendi adresiniz olmadan) görünür.

## Aynı odadasınız: Wi-Fi ile

1. Proxy Workbench'i açıp soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Tüm yöntemler ve ayarlar** düğmesine, ardından **Uygulamayı paylaşın** seçeneğine basın. **GitHub açılmıyor mu?** bölümünü açıp **İnternetsiz paylaş** düğmesine basın.
3. **Uygulamayı şunun için ekle** alanında diğer cihazın sistemini seçin.
4. **Wi-Fi ile paylaş** düğmesine basın. Bir QR kodu ve bir numara görürsünüz.
5. Diğer kişi aynı Wi-Fi ağına bağlanıp QR kodu kamerayla tarar ve sayfayı açar. Tarayıcı sertifika uyarısı gösterebilir; bu normaldir, sayfa sizin bilgisayarınızdadır. Ardından numarayı yazar.
6. Uygulamayı o sayfadan indirip açar.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Diğer cihaz için gösterilen kod ve numara" width="440">

Android telefondan işlem daha kısadır: **Daha fazla**, ardından **Uygulamayı paylaşın**, **GitHub açılmıyor mu?** ve **Wi-Fi ile paylaş** seçeneklerine dokunun. Wi-Fi'nin internete bağlı olması gerekmez; telefonun erişim noktası yeterlidir.

## USB bellekle götürün

1. Diğer bilgisayar için uygulamayı [indirme sayfasından](https://proxyworkbench.com/download.tr.html) indirin. [Sağlama toplamını karşılaştırın](../program/download-warnings.md#step-2-compare-the-checksum) ve dosyayı belleğe kopyalayın.
2. Proxy Workbench'i açın, **İnternet** bölümünü, ardından **Tüm yöntemler ve ayarlar** ve **Uygulamayı paylaşın** seçeneklerini seçin. **GitHub açılmıyor mu?** bölümünü açın, **İnternetsiz paylaş** düğmesine basın ve **Hangi sunucular verilsin** bölümünden sunucuları seçin.
3. **Dosya oluştur** düğmesine basın. Adı `.pwopen` ile biten bir dosya ve bir parola görürsünüz.
4. Dosyayı belleğe kopyalayın. Parolayı kâğıda yazıp ayrı yerde saklayın.
5. Diğer bilgisayarda iki dosyayı da bellekten kopyalayın ve [uygulamayı güvenle açın](../program/download-warnings.md#step-3-open-the-file).
6. Oradaki uygulamada aynı yeri açın: **Uygulamayı paylaşın → GitHub açılmıyor mu? → İnternetsiz paylaş**. **Bana bir dosya verildi** düğmesine basın, `.pwopen` ile biten dosyayı seçin ve parolayı yazın.
7. **Dosyayı denetle**, ardından **Sunucuları ekle ve dosyaları kaydet** düğmesine basın. Sonra **Bağlan** düğmesine basın.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: Dosya kaydedildi ve uygulama parolasını gösteriyor -->

**Bilmeniz gereken bir şey var.** Sunucularınızı alan kişi onları sizin gibi kullanabilir. Yalnızca güvendiğiniz kişilere verin.

## İşe yaramadıysa

- **Kaydedilen dosyayı bulamıyorsunuz.** Dosya yolunun yanındaki **Kopyala** düğmesine basın. Mac'te Finder'da Cmd+Shift+G'ye basıp yapıştırın. Windows'ta bir klasörün adres çubuğuna yapıştırın, sondaki dosya adını silip Enter'a basın.
- **Diğer bilgisayar uygulamanın bir parçasının eksik olduğunu söylüyor.** Büyük olasılıkla antivirüs silmiştir: [ne yapmalı](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Ya da o sistem için uygulamayı dosyaya koyduysanız **Dosyadan al** seçeneğine basıp `.pwopen` dosyasını seçin.
- **Parola kabul edilmiyor.** Kâğıttakiyle harf gruplarını karşılaştırın. Parolada I, L, O veya U harfleri bulunmaz.
- **Tarayıcı sayfanın sertifikasıyla ilgili uyarı gösteriyor.** Bu normaldir; sayfa bilgisayarınızdadır. Numarayı karşılaştırın.
- **Diğer kişinin iPhone'u var.** [iPhone'u bağlama](phone-iphone.tr.md) sayfasına bakın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
