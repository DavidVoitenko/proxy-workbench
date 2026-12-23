<!-- Generated. Edit packaging/readme/tr.yml and run python packaging/readme/build.py -->

<img src="docs/assets/icon.png" alt="" width="96" height="96">

# Proxy Workbench

**İki iş için tek bir ücretsiz uygulama: yaşadığınız yerde engellenen siteleri açın ve gerçekten çalışan proxy’ler bulun.** Bilgisayarınızda çalışır, yanıt veren bir sunucu veya proxy bulur, tarayıcınızı ve diğer programlarınızı onun üzerinden internete çıkarır. Açık kaynaklıdır, hesap gerekmez.

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · **Türkçe** · [日本語](README.ja.md) · [简体中文](README.zh-CN.md)

<table>
<tr>

<td width="50%" valign="top">

### Engellenen siteleri açın

Ağınızda haber siteleri, mesajlaşma uygulamaları veya başka hizmetler açılmıyor.

**1.** **Açık internet** bölümüne bir anahtar yapıştırın ve **Anahtar ekle** düğmesine basın. Anahtar, bir VPN hizmetinden, bir tanıdığınızdan veya kendi sunucunuzdan aldığınız `vless://…` gibi bir satırdır.

**2.** **Bağlan** düğmesine basın (ilk seferinde **İndir ve bağlan**) ve **Bağlandı** yazısını bekleyin.

**3.** Anahtarınız yok mu? **Anahtarım yok** düğmesine basın ve başka bir yol seçin.

**[İndirin →](#download)**

</td>

<td width="50%" valign="top">

### Çalışan proxy bulun

Proxy, bir siteye gönderdiğiniz istekleri başka bir adresten iletir. Testler, betikler ve ev sunucuları içindir.

**1.** **Tarama → Hızlı başlangıç** bölümünü açın ve bir amaç seçin ya da test etme izniniz olan bir siteyi yazın.

**2.** **Bul ve kontrol et** düğmesine basın. Uygulama, herkese açık listelerdeki adresleri en fazla üç dakika boyunca dener.

**3.** **Kopyala** düğmesine basın ya da programınıza **Rotasyonlu Gateway** bölümündeki tek adresi verin.

**[Demoyu deneyin →](https://davidvoitenko.github.io/proxy-workbench/demo.html)**

</td>

</tr>
</table>

**[4.0.0 sürümünü indirin](#download)** · [Kullanım kılavuzu](docs/manual.en.md) · [Tüm kılavuzlar](docs/README.md) · [Web sitesi](https://davidvoitenko.github.io/proxy-workbench/)

## Neler yapabilir

### Engellenen siteleri açın

- **[Anahtarlar ve abonelikler](docs/start/i-have-a-key.md).** VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, WireGuard. Uygulama en hızlısını seçer, biri çalışmaz olunca başkasına geçer.
- **Siteleri siz seçersiniz.** Anahtar üzerinden neyin açılacağına siz karar verirsiniz: her şey, yalnızca listenizdeki siteler ya da listenizdekiler (örneğin bankanız) hariç her şey.
- **[Anahtar yoksa](docs/start/no-key.md).** Bazı siteleri doğrudan açın, [Telegram](docs/start/telegram.md) mesajlarını geri getirin ya da Cloudflare WARP, herkese açık sunucular veya (Tor Browser kuruluysa) Tor kullanın.
- **[Bir site neden açılmıyor](docs/start/site-does-not-open.md).** Olası neden ve işe yarayabilecek çözümler, [yalnızca izin verilen sitelerin açıldığı](docs/start/allowed-sites-only.md) yerlerde de.
- **[Kendi sunucunuz](docs/start/own-server.md).** Debian veya Ubuntu yüklü bir sunucu kiralayın. Uygulama her değişikliği gösterir, sonra sunucuyu ayarlar.
- **Telefon ve aile.** [Android](docs/start/phone-android.md), [iPhone](docs/start/phone-iphone.md), [USB bellekte uygulama](docs/start/without-internet.md) ve internet sağlayıcınız başkalarının size bağlanmasına izin veriyorsa [yakınınız için sizin internetiniz](docs/start/help-relatives.md).
- **[Çalışmıyor mu?](docs/start/it-does-not-work.md)** Gördüğünüz mesajı ve hangi düğmeye basacağınızı bulun.

### Çalışan proxy bulun

- **[Toplayın](docs/start/find-free-proxies.md).** Herkese açık 112 liste baştan seçilidir. [Kendi listenizi](docs/start/check-my-list.md) ve ücretli proxy’leri ekleyin.
- **Kontrol edin.** Test etme izniniz olan sitelere gerçek istekler gönderilir: yanıt süresini, ülkeyi ve her başarısızlığın nedenini görürsünüz. Kontroller bilgisayarda veya NAS’ta zamanlanmış olarak da yapılabilir.
- **[Kullanın](docs/start/one-address.md).** Tek adres, `127.0.0.1:8899`, HTTP ve SOCKS5 kabul eder ve proxy’leri sizin yerinize değiştirir. TXT, CSV veya JSON olarak dışa aktarabilirsiniz.
- **[Otomatikleştirin](docs/start/api-mcp-n8n.md).** Betikler, yapay zekâ ajanları ve n8n.

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Proxy Workbench sonuç tablosu: her proxy’nin yanıt süresi ve kontrol sonucu" width="900"></a>

*Bir proxy kontrolünün sonuçları. Arayüzü örnek verilerle incelemek için ekran görüntüsüne tıklayın.*

<a id="download"></a>

## 4.0.0 sürümünü indirin

Windows ve Mac’te başka bir şey kurmanız gerekmez. Engellenen sitelere ilk bağlandığınızda uygulama GitHub’dan yaklaşık 20 MB’lık bir bileşen indirir. Güncelliyor musunuz? Önce [verilerinizin bir kopyasını kaydedin](docs/storage.md#copy-a-workspace-in-desktop).

> **4.0.0 sürümünün Mac ve Windows dosyalarında yayıncı imzası yoktur.** Windows ve macOS bu konuda sizi uyarır. Önce dosyayı kimsenin değiştirmediğini kontrol edin: dosyanın SHA-256 değeri, yani 64 karakterlik parmak izi, [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) içindeki satırıyla aynı olmalıdır. Sağlama değeri yoksa veya farklıysa **dosyayı açmayın**. Değerlerin aynı olması yayıncıyı doğrulamaz. [Sisteminiz uyarı verirse ne yapmalısınız](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>SHA-256 nasıl kontrol edilir</summary>

`FILE` yerine dosyanın adını yazın.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

</details>

Kendi satırınızdaki ilk dosyayı alın. Çipin veya işlemcinin adı, Apple menüsündeki **Bu Mac Hakkında** penceresinde yazar.

| Sistem | İndir |
| --- | --- |
| Windows (x64, neredeyse tüm PC’ler) | [Yükleyici](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [Taşınabilir ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| Mac, Apple çipi (M1 ve sonrası) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| Mac, Intel işlemci | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| Android 10+ (ARM64, çoğu telefon) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) · [ARMv7](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-armv7.apk) · [x86-64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-x86_64.apk) |
| Linux | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Linux, Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Kurulum](docs/manual.en.md#install) |

[Tüm dosyalar](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Kaynak kodu](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

## Neleri vaat etmez

- Her ağda işe yarayan bir yol yok. Yalnızca izin verilen sitelerin açıldığı yerlerde sonuç, sunucunun adresine, bölgeye ve operatöre bağlıdır.
- Proje sunucu işletmez, anahtar satmaz. Herkese açık sunucular ve ücretsiz proxy’ler tanımadığınız kişilere aittir: üzerlerinden asla parola girmeyin, bankanızı açmayın.
- Bu, anonimlik değildir. Sunucunun sahibi hangi sitelere girdiğinizi görür, sunucuyu kiraya veren şirket de genellikle kiracının kim olduğunu bilir.
- Başarılı bir kontrol o site ve o an için geçerlidir.
- VPN ve engellenen sitelerle ilgili yasalar ülkeden ülkeye farklıdır ve değişir. Önce sizin için neyin geçerli olduğunu öğrenin.
- Her özellik gerçek ağlarda test edilmiş değil, Android uygulaması ise gerçek telefonlarda hiç denenmedi. Şimdiye kadarki sonuçlar (Rusça): [proxy](https://davidvoitenko.github.io/proxy-workbench/roadmap.html), [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel).

## Gizlilik

Hesap, kullanım analizi veya otomatik çökme raporu yok. Anahtarlar ve sonuçlar bilgisayarınızda kalır.<br>
Bağlandığınız siteler, sunucular ve proxy’ler isteklerinizi görür. [Ayrıntılar](docs/privacy.md)

## Geliştiriciler için

- **[API](docs/api.md).** Yerel HTTP üzerinden kontrol başlatın ve sonuçları okuyun.
- **[MCP](docs/mcp-status.md).** Yapay zekâ ajanları için yerel sunucu, varsayılan olarak yalnızca okur.
- **[n8n](docs/n8n.md).** Topluluk düğümleri: `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Sunucu veya NAS için proxy kontrolü, API ve gateway.
- **[Komut satırı](docs/guide.md).** Python paketinde `proxy-workbench --help`, Windows’ta kurulum sırasında PATH’e eklerseniz `proxy-workbench-cli --help`.

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## Katkıda bulunun

Burada yeni misiniz? [good first issue](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) etiketli bir görev seçin. Her birinde ilgili dosyalar ve sonucun nasıl kontrol edileceği yazar. Sorularınızı ve fikirlerinizi [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions) bölümüne İngilizce veya Rusça yazabilirsiniz. Adımlar [CONTRIBUTING.md](CONTRIBUTING.tr.md) dosyasındadır.

Yardım eden herkese teşekkürler:

[![Katkıda bulunanlar](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## Lisans

[MIT](LICENSE). Android uygulamasının kendi lisansı vardır: [GPL-3.0](native/android-vpn/LICENSE).

[Değişiklik geçmişi](CHANGELOG.md) · [Planlar](docs/next.tr.md)
