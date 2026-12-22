# Proxy Workbench

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · **Türkçe** · [日本語](README.ja.md) <!-- 简体中文: README.zh-CN.md -->

[İndir](#333-sürümünü-indirin) · [Kullanım kılavuzu](docs/manual.en.md) · [Özellik haritası · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [VPN](docs/vpn-personal.md) · [Planlar](docs/next.md#en)

*Yukarıdaki kılavuz bağlantısı İngilizce sürümü açar.*

**İhtiyacınız olan hizmetlerle çalışan ücretsiz proxy’ler bulun.**

Kendi listeniz olması gerekmez: Proxy Workbench herkese açık kaynaklardan adres toplar, seçtiğiniz hizmetlere gerçek istekler gönderir ve beklenen yanıtı veren proxy’leri tutar. Yanıt sürelerini ve kontrollerin neden başarısız olduğunu görürsünüz. Uygun adresleri dışa aktarın veya tek bir yerel gateway üzerinden kullanın. Kendi proxy’lerinizi de içe aktarabilirsiniz.

**[Demoyu deneyin](https://davidvoitenko.github.io/proxy-workbench/demo.html)　·　[3.3.3 sürümünü indirin](#333-sürümünü-indirin)　·　[Android’de VPN kurun](docs/personal-vpn-android.md)**

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Her proxy için yanıt süresini ve kontrol sonucunu gösteren Proxy Workbench sonuç tablosu" width="900"></a>

*Arayüzü örnek verilerle denemek için ekran görüntüsüne tıklayın.*

## 3.3.3 sürümünü indirin

Windows ve Mac sürümleri Python’u içerir. Güncellemeden önce çalışma alanınızı yedekleyin.

> **Mac ve Windows için 3.3.3 sürümlerinde yayıncı imzası yoktur.** İndirilen bir dosyayı açmadan önce SHA-256 değerini, aynı sürüm ve dosya adı için güvenilir bir kaynaktaki değerle, 64 karakterin tamamını kontrol ederek karşılaştırın. Sağlama değeri yoksa, farklıysa veya uyarı devam ediyorsa **dosyayı açmayın**. Sağlama değerinin eşleşmesi yayıncının kimliğini doğrulamaz. [Sisteminiz uyarı verirse ne yapmalısınız](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>SHA-256 nasıl kontrol edilir</summary>

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

</details>

| Sistem | İndir |
| --- | --- |
| Windows x64 | [Yükleyici](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [Taşınabilir ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip) |
| Mac · Apple Silicon | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip) |
| Mac · Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip) |
| Android 10+ · ARM64 · Workbench VPN | [APK](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk.sha256) |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Kurulum](docs/manual.en.md#install) |

[Tüm dosyalar](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.3.3) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS) · [Kaynak kodu](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz)

## Hızlı başlangıç

1. **Kaynaklar** bölümünde önceden seçilmiş herkese açık kaynaklarla başlayın veya kendi HTTP, HTTPS, SOCKS4 ya da SOCKS5 adreslerinizi ekleyin. Parola korumalı kayıtları **Proxy’lerim** bölümünde saklayın.
2. Siteyi ve beklenen yanıtı belirleyin, ardından bir kontrol başlatın. Her denemeyi görmek için **Sonuçlar → Güncel** bölümünde bir satırı açın.
3. Uygun adresleri dışa aktarın veya [yerel gateway](docs/manual.en.md#gateway)’i başlatıp adresini uygulamanıza girin.

## Neler yapabilirsiniz

- **Kaynakları bulun ve karşılaştırın.** Yeni kurulumlarda desteklenen 106 herkese açık kaynak etkindir. Kendi listelerinizi ekleyin, hangi kaynakların çalışan benzersiz adresler verdiğini görün ve sonuçların ne kadar süre kullanılabilir kaldığını kontrol edin.
- **Gerçek ihtiyacınıza göre test edin.** Test etme izniniz olan bir veya birkaç hizmeti kontrol edin. Başarıyı durum koduna veya beklenen içeriğe göre tanımlayın, yanıt sürelerini ve hata ayrıntılarını karşılaştırın, sonuçları güncel tutmak için kontrolü tekrarlayın. Başarılı bir sonuç yalnızca o hizmet ve o kontrol için geçerlidir.
- **Doğrulanmış adresleri kullanın.** Sonuçları filtreleyip dışa aktarın, yerel bir HTTP/SOCKS5 gateway kullanın veya kontrolleri Docker ile bir NAS üzerinde çalıştırın. Entegrasyonlar için yerel API, MCP ve n8n desteği vardır. Android için Workbench VPN, kendi sunucularınızla kullanılan ayrı bir uygulamadır; VPN sunucusu sağlamaz.

## Yapay zekâ ajanları, n8n ve betikler

- **Yapay zekâ ajanları için MCP sunucusu.** 18 araç: havuz ve gateway durumu, iş ilerlemesi ve açıkça izin verirseniz özel bir kontrol veya onaylanmış tek bir çalıştırma. Varsayılan olarak salt okunurdur ve her ajan için istek sınırı vardır. Yalnızca `127.0.0.1` üzerinde çalışan bir Proxy Workbench ile iletişim kurar.
  İstemci kurulumu, araçlar ve sınırlar: [MCP kılavuzu](docs/mcp-status.md)
- **n8n topluluk düğümleri.** Kendi sunucunuzdaki n8n’e `n8n-nodes-proxy-workbench` paketini kurun (Settings → Community nodes): gateway izleme, tetikleyici, kontroller ve çalıştırma durumu. [n8n kılavuzu](docs/n8n.md)
- **Herhangi bir uygulama veya betik.** Rotasyonlu gateway adresini girin: `127.0.0.1:8899` (tek portta HTTP ve SOCKS5). Dilerseniz [yerel API](docs/api.md)’yi veya [Docker imajını](docs/docker.md) kullanın.

## 3.3.3 sürümündeki yenilikler

- **Android için VPN.** Masaüstü uygulamasında kendi Trojan/TLS sunucularınızı seçin ve tek bir dosyayla telefonunuza aktarın. Liste varsayılan olarak şifrelenir. [Workbench VPN’i kurun](docs/personal-vpn-android.md)
- **Gateway portunuz değişmez.** Windows’ta ağ değiştirirken her uygulamanın proxy ayarını yeniden yapmanız gerekmez.
- **Windows’ta Alt+Tab ile denetim.** Windows 11 ARM64’te bildirim alanı simgesi görünmüyorsa Proxy Workbench penceresine geçin. Buradan arayüzü açabilir, gateway’i başlatabilir veya duraklatabilir ya da programdan çıkabilirsiniz.

## Özellik haritası

196 maddeden **129’u doğrulandı**, **24’ü ise geliştirildi ve doğrulanmayı bekliyor**. İlgili özellikleri, test edilen ortamları ve kalan işleri görmek için bir sayıya tıklayın. Etkileşimli harita Rusçadır.

| Alan | [Doğrulandı](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified) | [Doğrulama bekliyor](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) | [Başladı](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) | [Başlamadı](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open) | [Ertelendi](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred) | [Kapsam dışı](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Temel özellikler](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core) | [54](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=verified) | [7](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=review) | [2](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=partial) | 0 | 0 | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=limited) |
| [Eklentiler](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra) | [22](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=verified) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=review) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=partial) | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=open) | 0 | [3](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=limited) |
| [VPN ve ilgili araçlar](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn) | [53](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=verified) | [13](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=review) | [8](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=partial) | 0 | [5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=deferred) | [19](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=limited) |
| **[196 maddenin tümü](https://davidvoitenko.github.io/proxy-workbench/roadmap.html)** | **[129](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified)** | **[24](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review)** | **[14](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial)** | **[1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open)** | **[5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred)** | **[23](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited)** |

**VPN ve cihazlar.** Android 10+ ARM64 için Workbench VPN kendi sunucularınızı gerektirir. Uygulamayla birlikte sunucu gelmez. Bilgisayarda sistem genelinde tünel için ayrı hizmetler gerekir. [Kişisel bağlantılar](docs/vpn-personal.md) · [Cihaz profilleri](docs/vpn-devices.md) · [VPN ile ilgili 31 madde · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Katkıda bulunun

Burada yeni misiniz? [Başlangıç için uygun bir görev](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) seçin. Her görevde ilgili dosyalar ve sonucun nasıl kontrol edileceği yazar. Sorularınızı ve fikirlerinizi [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions) bölümüne İngilizce veya Rusça yazabilirsiniz. Adımlar [CONTRIBUTING.md](CONTRIBUTING.md) dosyasındadır.

Yardım eden herkese teşekkürler:

[![Katkıda bulunanlar](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

[Tüm kılavuzlar](docs/README.md) · [API](docs/api.md) · [Docker](docs/docker.md) · [Gizlilik](docs/privacy.md) · [Değişiklik geçmişi](CHANGELOG.md) · [Katkıda bulunun](CONTRIBUTING.md) · [MIT](LICENSE)
