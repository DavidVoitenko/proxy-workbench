---
layout: manual
lang: tr
title: "Proxy Workbench’i kullanmaya başlama"
description: "Uygulamayı kurun, ilk listenizi kontrol edin, yerel gateway’i bağlayın ve çalışan proxy’leri dışa aktarın. Kısa Türkçe kılavuz."
back_to_top: "Başa dön"
all_guides: "Tüm kılavuzlar"
---

# Proxy Workbench’i kullanmaya başlama

*Türkçe · Bu kısa bir sürümdür; [kılavuzun tamamı İngilizcedir](manual.en.md). Metinler farklıysa İngilizce sürüm geçerlidir.*

[Kurulum](#install) · [İlk kontrol](#check) · [Gateway](#gateway) · [Dışa aktarma](#export) · [Sorun giderme](#help)

<a id="install"></a>

## Proxy Workbench’i kurma

> **Bu yükleyiciler imzasızdır.** SHA-256 değerini aynı dosyaya ait güvenilir bir değerle karşılaştırın. Değer farklıysa veya bulunamıyorsa dosyayı açmayın. [İndirme uyarıları](download-warnings.tr.md). Sağlama toplamı yayıncıyı doğrulamaz.

- **M serisi çipli Mac (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip)
- **Mac · Intel** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip)
- **Windows x64** · [Yükleyici](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [Taşınabilir ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip)
- [Python wheel paketi](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Tam kaynak arşivi](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS)

Kurulumdan önce çalışma alanınızı yedekleyin. Windows 11 ARM64’te oturum açıldığında tepsi simgesi görünmeyebilir. **Alt+Tab** tuşlarına basıp Proxy Workbench penceresini seçin veya uygulamayı yeniden başlatın.

**Wheel paketini kurun.** SHA-256 değerini doğruladıktan sonra bir Python 3.11+ sanal ortamını etkinleştirin. Şu komutları indirme klasöründe çalıştırın.

```sh
python -m pip install ./proxy_workbench-3.3.3-py3-none-any.whl
proxy-workbench
```

Linux’ta veya Python 3.11+, Git ve pipx bulunan başka bir bilgisayarda, etiketlenmiş kaynak sürümü kurup masaüstü uygulamasını başlatın.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.3.3
proxy-workbench
```

Kurulumdan sonra çalıştırılabilir dosya bulunamazsa `pipx ensurepath` komutunu çalıştırın, ardından yeni bir terminal açın. Mevcut bir kaynak kod kopyasında `Start.bat`, `Start.command` veya `./run.sh` dosyasını kullanın.

<a id="check"></a>

## İlk kontrol

1. Kendi denetiminizdeki bir listeyi kullanın. **Kaynaklar** bölümüne parolasız bir adres ekleyin. Kimlik bilgisi gerektiren hesaplar için [kaynak kod kopyasındaki](personal.md) **Proxy’lerim** bölümünü kullanın.
2. **Tarama** bölümünde, kontrol etme izniniz olan bir HTTPS sayfası seçin. Beklenen durum kodunu belirleyin. Sayfa HTTP 200 ile de hata döndürebiliyorsa yalnızca başarılı yanıtta yer alan kısa bir metni de zorunlu tutun.
3. Kontrolü başlatın. **Sonuçlar → Güncel** bölümünü açın ve bir yanıtı genişletin. Hizmetin beklendiği gibi yanıt verdiğini doğrulayın. Yalnızca bağlantının kurulmuş olması yeterli değildir.
4. Uygun bir adresi kopyalayın veya dışa aktarın. Liste kısaysa yeni kontroller eklemeden önce hataları ve ülke filtresini inceleyin.

![Durumları ve gecikme sürelerini gösteren sonuç tablosu](assets/screenshots/results-dark.png)

CLI’da kimlik bilgisi içermeyen yerel bir liste için dosya adını ve URL’yi kendi değerlerinizle değiştirin. Komut ayrı bir veri klasörü oluşturur.

```sh
proxy-workbench run --no-sources --input ./my-proxies.txt --url https://example.org/health --data ./my-run
```

<a id="gateway"></a>

## Uygulama bağlama

**Ağ geçidi** bölümünü açın, yerel gateway’i başlatın ve gösterilen adresi kopyalayın. Bu adresi uygulamanızın proxy ayarlarına girin. Tipik değerler `http://127.0.0.1:8899` ve `socks5h://127.0.0.1:8899` şeklindedir. Uygulamada gösterilen gerçek portu kullanın. Erişimi bilerek paylaşmak istemiyorsanız LAN erişimini kapalı tutun.

Kendi sayfanızı o uygulamadan test edin. Tarayıcı bağlanamıyorsa gateway’de en az bir güncel uygun proxy bulunduğunu ve gateway’in hâlâ çalıştığını kontrol edin. Gateway’i durdurduğunuzda tarayıcının önceki proxy ayarını geri yükleyin. Hassas trafiği yalnızca güvenilir uç noktalar üzerinden yönlendirin.

<a id="export"></a>

## Sonuçları dışa aktarma

**Sonuçlar** bölümünde önce filtreleri uygulayın ve sonuç sayısını inceleyin. Her satırda bir adres için TXT, tablo için CSV, başka bir program için JSON seçin. Dışa aktarılan dosyalar anlık görüntülerdir. Eski bir dosyayı kullanmadan önce güncelliğini yeniden kontrol edin. Kimlik bilgilerini, özel listeleri ve tanılama raporlarını herkese açık issue’lara eklemeyin.

Mevcut ölçümleri yeni bir kontrol yapmadan yeniden dışa aktarmak için önceki dizini kullanın.

```sh
proxy-workbench export --data ./my-run --top 20 --sort quality
```

<a id="help"></a>

## Sorun giderme

### Hız ölçerken ilerleme duruyor

İlk kontrolde hız URL’sini boş bırakın. Yalnızca küçük bir seçimi, size ait bir dosyayla ölçün. Kaynak kod kopyasında hem bayt miktarını hem de toplam indirme süresini sınırlayın; örneğin `--speedtest-bytes 5000000 --speedtest-timeout 12`. Süre sınırı, yavaş ama kesintisiz aktarımlar dahil indirmenin tamamı için geçerlidir. [Hız sınırları](speed-test.md) · [Issue 33](https://github.com/DavidVoitenko/proxy-workbench/issues/33)

### Güncel sonuç görünmüyor

Orijinal hedefi, beklenen yanıtı, son kontrol zamanını ve seçili profili inceleyin. Hedef 429 veya 503 döndürüyorsa önerilen bekleme süresine uyun. Yalnızca tek bir hesapta oturum açılamıyorsa hesabı ve bitiş tarihini kayıtlı olduğu özel depoda kontrol edin. [Hata iletileri](error-messages.md) · [Ayrıntılı kılavuz](guide.md)

Yalnızca İngilizce: [yerel API](manual.en.md#api) · [sık sorulan sorular](manual.en.md#faq) · [her bölümün gelişmiş seçenekleri](manual.en.md)
