# Sisteminiz bir indirme için uyarı gösterirse

*Türkçe · [İngilizce orijinal](download-warnings.md#if-your-system-warns-about-a-download). Metinler farklıysa İngilizce sürüm geçerlidir.*

**Durun ve dosyayı açmayın.** Güvenlik korumalarını açık tutun. Sistem dosyayı karantinaya aldıysa veya kaldırdıysa bu kararı değiştirmeyin. Uyarının adını, dosya adını, sürümü ve sürüm bağlantısını not edin. Tek başına bir uyarı, bunun yanlış alarm olduğunu göstermez.

3.3.3, 3.3.2, 3.3.1, 3.3.0, 3.2.0 ve 3.1.0 yükleyicilerinde yayıncı imzası yoktur. 3.2.0 için, `SHA256SUMS` dahil [12 dosyanın tamamını kapsayan ayrı listeyi](checksums-v3.2.0.txt) kullanın. [Doğrulama komutu](signing.md#release-320) çevrimdışı çalışır. Elle kontrol için aynı sürüme ve mimariye ait SHA-256 değerini güvenilir bir kaynaktan edinin. Sağlama toplamı içeren sürümlerde, Windows dosyası için sonuna `.sha256` eklenmiş aynı dosya adını, disk görüntüsü için ise `SHA256SUMS-macos-arm64` veya `SHA256SUMS-macos-x86_64` içindeki tam adı arayın. Eşleşen bir kayıt yoksa dosyayı açmayın.

İndirme klasöründe `FILE` yerine dosyanın tam adını yazın ve sisteminize uygun komutu çalıştırın. Büyük/küçük harf farkını göz ardı ederek 64 karakterin tamamını karşılaştırın.

- Windows PowerShell · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`
- macOS Terminal · `shasum -a 256 'FILE'`

[Projenin sürümler sayfasını](https://github.com/DavidVoitenko/proxy-workbench/releases), sürümü, platformu ve mimariyi kontrol edin. İmzalı dosyalarda, dijital imza ayrıntılarındaki yayıncıyı kontrol edin. Sürümle birlikte bir derleme kanıtı (attestation) sunuluyorsa [derlemenin kaynağını](signing.md#verify-the-build-origin) beklenen depo ve commit ile karşılaştırarak doğrulayın.

Özet değeri farklıysa, dosyanın kaynağı belirsizse veya uyarı sürüyorsa kurulumu durdurun. Uyarı metnini ve sürüm ayrıntılarını güvenlik ekibinizle paylaşın. Dosyayı, kişisel bilgilerinizi ve anahtarlarınızı kimseyle paylaşmayın.

## Bir sürümü GitHub üzerinden kontrol etme

3.1.0 ve 3.2.0 sürümlerinde eksiksiz bir kanıt seti yoktur. Kanıtları ve ortak bir `SHA256SUMS` dosyası olan sürümlerde bu dosyayı, indirdiğiniz sürüm dosyasıyla birlikte indirin. `verify-release` komutunu içeren, güvenilirliği ayrıca sağlanmış bir Proxy Workbench kurulumu ve kimliği doğrulanmış GitHub CLI (`gh`) kullanın. `vVERSION` yerine tam etiketi, `FILE` yerine indirdiğiniz dosyanın yolunu yazın. Tam kontrol için, manifestler ve sağlama toplamı listeleri dahil tüm ekleri içeren ayrı bir `DIR` dizini kullanın. GitHub’ın otomatik oluşturduğu iki “Source code” bağlantısını dahil etmeyin.

```sh
proxy-workbench verify-release vVERSION FILE
proxy-workbench verify-release vVERSION --all DIR
```

Komut, etiket ve dosya meta verilerini, ayrıca özet değerine göre kanıtları sorgulamak için `gh` kullanır. Dosya içerikleri bilgisayarınızdan çıkmaz. Belirli bir commit’e sabitlemek için `--commit` seçeneğini, bağımsız olarak incelenmiş commit’in 40 karakterinin tamamıyla birlikte ekleyin. Başarılı sonuç, kontrol edilen baytların projenin sürüm iş akışından geldiğini doğrular. [Yayıncı imzasını ayrıca kontrol edin](signing.md). Dosyanın sonradan elle yeniden yüklenmiş olabileceğini gösteren durumlar dahil, herhangi bir hatada durun. 3.1.0 sürümünde böyle bir kanıt yoktur.

## Çevrimdışı SHA-256 kontrolü

3.1.0 için [tam listeyi](checksums-v3.1.0.txt) kullanın ve [tek dosya veya klasörün tamamı için verilen talimatları](signing.md#release-310) izleyin. Liste, sürüm yayımlandıktan sonra hazırlanmıştır. Yayıncı imzası veya derleme kanıtı yerine geçmez.

Otomatik karşılaştırma için, güvenilirliği ayrıca sağlanmış bir proje kopyası (checkout) ve Python 3.11 veya daha yeni bir sürüm kullanın. Komutları projenin kök dizininde çalıştırın ve `VERSION` içeren örnek dosya adlarını gerçek adlarla değiştirin.

Tek bir indirme için eşleşen `.sha256` dosyasını indirilen dosyanın yanına koyun. Alternatif olarak, ikinci bağımsız değişken olarak ortak `SHA256SUMS` dosyasını veya ilgili macOS mimarisinin sağlama toplamı listesini verin.

```sh
python packaging/check_download.py proxy-workbench-VERSION-windows-x64-setup.exe
python packaging/check_download.py proxy-workbench-VERSION-macos-arm64.dmg SHA256SUMS-macos-arm64 --json
```

Kontrol aracı, indirilen dosyayı çalıştırmadan ve veri göndermeden yerel dosyaları okur. Büyük/küçük harfe duyarlı, birebir aynı tek bir dosya adı eşleşmesi gerekir. Çıkış kodu 0 sağlama toplamının eşleştiğini, 1 eşleşmediğini veya kontrolün tamamlanmadığını, 2 ise komut söz diziminin geçersiz olduğunu belirtir.

**Eşleşen bir SHA-256 değeri, dosyanın güvenli olduğunu veya kimin tarafından hazırlandığını kanıtlamaz.** Hem dosyayı hem de sağlama toplamını değiştiren bir saldırgan eşleşme sağlayabilir. Sonuç hiçbir zaman dosyayı çalıştırma onayı değildir.

Yalnızca İngilizce: [JSON ve sağlama toplamı biçimi](download-warnings.md#json-and-checksum-format) · [bakımcılar için sürüm öncesi raporlar](download-warnings.md#review-existing-reports-before-a-release)
