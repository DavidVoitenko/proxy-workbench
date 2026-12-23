<!-- Generated. Edit packaging/readme/tr.yml and run python packaging/readme/build.py -->

<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp"><img src="docs/assets/hero-light.webp" alt="Parlak bir yola açılan bahçe kapısı; ışık saçan bir küre, büyük yuvarlak güç düğmeli bir dizüstü bilgisayar ve telefon" width="100%"></picture>

# Proxy Workbench

**Ücretsiz VPN ve proxy’ler, tek uygulamada. Tek düğme, hesap gerekmez.**

**Bağlan** düğmesine basın: uygulama engellenen siteleri açan bir yol bulur ve kendisi bağlanır.

<a href="#download"><img src="docs/assets/readme/download.tr.svg" alt="İndir" height="56"></a>

Windows · macOS · Linux · Android · App Store’dan uygulamayla iPhone

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=s%C3%BCr%C3%BCm&amp;color=0f9d6b" alt="sürüm" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=indirme&amp;color=0f9d6b" alt="indirme" height="20"></a> <a href="LICENSE"><img src="https://img.shields.io/static/v1?label=lisans&amp;message=MIT&amp;color=0f9d6b" alt="lisans" height="20"></a>

<sub><a href="README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <b>Türkçe</b> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

</div>

<a id="download"></a>

## 4.0.0 sürümünü indirin

Sisteminizin yanındaki ilk dosyayı indirin. Windows ve Mac’te başka bir şey kurmanız gerekmez. İlk bağlantıda uygulama, GitHub’dan yaklaşık 20 MB’lık bir parçayı kendi indirir.

<details>
<summary>Windows veya macOS dosya için uyarı mı veriyor? Nasıl kontrol edip açabilirsiniz</summary>

Mac ve Windows için 4.0.0 derlemelerinin yayıncı imzası yoktur. Bu yüzden sistem uyarı verir. Önce dosyanın değiştirilmediğini kontrol edin: 64 karakterlik SHA-256 değeri, [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) dosyasındakiyle aynı olmalı. Sağlama değeri yoksa veya farklıysa **dosyayı açmayın**. Değerlerin aynı olması yayıncıyı doğrulamaz.

`FILE` yerine dosyanın adını yazın:

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[Sisteminiz uyardığında ne yapmalı: adım adım](docs/download-warnings.md#if-your-system-warns-about-a-download). Hangi Mac sizde? Apple menüsündeki **Bu Mac Hakkında** bölümünde işlemci veya çip yazar. Güncelliyor musunuz? Önce [verilerinizin bir kopyasını alın](docs/storage.md#move-to-another-computer): uygulamayı kapatıp tüm veri klasörünü kendiniz kopyalayın. Uygulamanın kopyalama özelliği VPN bağlantılarınızı, kendi sunucularınızı ve kayıtlı proxy’leri almaz.

</details>

| Sistem | İndir |
| --- | --- |
| **Windows** (x64, çoğu bilgisayar) | [Yükleyici](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [Taşınabilir ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, Apple işlemcili (M1 ve sonrası) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, Intel işlemcili | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| **Android** 10 veya sonrası (ARM64, çoğu telefon) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) |
| **iPhone** | [Uygulamamıza gerek kalmadan üç bağlantı yolu](docs/start/phone-iphone.tr.md) |
| Python 3.11 veya sonrası olan her sistem | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Kurulum](docs/manual.en.md#install) |

[Tüm indirmeler](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Kaynak kodu](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

Birinin GitHub’a erişimi yok mu? [Uygulamayı internet olmadan ulaştırın](docs/start/without-internet.tr.md).

<p align="center"><a href="docs/start/connect.tr.md"><img src="docs/assets/screenshots/open/connected.webp" alt="İnternet sayfası: ülke ve büyük yuvarlak düğmeyle bağlantı durumu" width="76%"></a> <a href="docs/start/phone-android.tr.md"><img src="docs/assets/screenshots/open/android-on.webp" alt="Telefonda Workbench VPN: bağlı, ülke ve hız bilgileri" width="21%"></a></p>

<table>
<tr>

<td width="50%" valign="top">

### Engellenen siteleri açın

Bilgisayar ve telefon için ücretsiz VPN.

**1.** Uygulamayı açın ve **İnternet** bölümünü seçin.

**2.** **Bağlan** düğmesine basın. Uygulama, ücretsiz başkalarının sunucularını kullanmak için bir kez izin ister.

**3.** **Bağlandınız** veya **Açık, sunucusuz** yazısını bekleyin, ardından siteyi açın.

**[Adım adım bağlantı kılavuzu →](docs/start/connect.tr.md)**

</td>

<td width="50%" valign="top">

### Çalışan proxy bulun

Test, betik ve programlar için ücretsiz adresler.

**1.** **Test** bölümünü seçip kontrol edebileceğiniz bir site yazın veya alanı boş bırakın.

**2.** **Bul** düğmesine basın. Uygulama yalnızca o siteyi gerçekten açan proxy’leri tutar.

**3.** **Kopyala** düğmesine basın ya da programınıza proxy’leri kendi değiştiren tek bir adres verin.

**[Proxy bulma kılavuzu →](docs/start/find-free-proxies.tr.md)**

</td>

</tr>
</table>

## Ücretsiz veya kendi proxy’niz ya da sunucunuz

Uygulama her durumda ücretsizdir. Önce tek düğmeyi deneyin. Sabit bir adres isterseniz satın aldığınız bir proxy kullanın. VPN satın aldıysanız o VPN’in uygulamasını kullanın.

|  | Başkalarının ücretsiz sunucuları | Kendi proxy’niz | Kendi sunucunuz, deneyimli kullanıcılar için |
| --- | --- | --- | --- |
| **Ücret** | Ücretsiz | Satıcının belirlediği ücret | Hosting şirketine ödenen küçük sunucu kirası |
| **Hız** | Her seferinde değişir. Uygulama bulduklarının en hızlısını seçer | Genellikle sabittir; satıcıya göre değişir | Sabit; başkalarıyla paylaşmazsınız |
| **Açtığınız siteleri kim görür?** | Sunucuyu işleten tanımadığınız biri. Ücretsiz proxy kullanıyorsanız veya sunucu yoksa internet sağlayıcınız da görür | Satıcı ve internet sağlayıcınız | Hosting şirketi adresleri görebilir ve ödemeyi kimin yaptığını bilir |
| **Uygun olduğu işler** | Siteler, haberler ve videolar. Parola ve banka işlemleri için uygun değil | Günlük kullanım, sabit adres ve seçtiğiniz ülke | Günlük kullanım, e-posta, iş ve ailenizle paylaşım |
| **Başlangıç** | [Tek düğmeye basın](docs/start/connect.tr.md) | [Satıcının gönderdiği satırı yapıştırın](docs/start/own-proxy.tr.md) | [Kurulumu uygulamaya yaptırın](docs/start/own-server.tr.md) |

## Yapabildikleri

| Neler yapabilir? | Bilgisayarda | Android telefonda |
| --- | --- | --- |
| Engellenen siteleri tek düğmeyle açın | ✓ | ✓ |
| Ülkeyi seçin | ✓ | ✓ |
| Kendi proxy’niz üzerinden bağlanın | ✓ | ✓ |
| Bankanızı VPN dışında bırakın | ✓ | ✓ |
| Bir sitenin neden açılmadığını öğrenin | ✓ | ✓ |
| Yapay zekâ hizmetlerinin kabul ettiği bir yol bulun | ✓ |  |
| Sunucusuz Telegram’ı yeniden kullanın | ✓ |  |
| Yalnızca izin verilen sitelerin açıldığı ağlar için sunucu yedeği tutun | ✓ | ✓ |
| Ücretsiz proxy bulun ve kendi sitelerinizde kontrol edin | ✓ |  |
| Programlar için tek adres, arkasında değişen proxy’ler | ✓ |  |
| Uygulamayı internet olmadan ulaştırın | ✓ | ✓ |
| Yeniden başlatınca yeniden bağlanın | ✓ | ✓ |
| Kendini güncellesin | ✓ | ✓ |
| API, MCP, n8n ve Docker | ✓ |  |

Uygulama işinize yaradı mı? Bu sayfanın başındaki yıldızı verin; böylece başkaları da uygulamayı bulabilir.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="docs/assets/readme/star.svg" alt="Star" height="44"></a>

No GitHub account? Send somebody the [link to the website](https://davidvoitenko.github.io/proxy-workbench/).

### Bilgisayarınızda VPN

- **[Tek düğme](docs/start/connect.tr.md).** Uygulama çalışan bir yol arar: sunucusuz, ücretsiz sunucular üzerinden veya kontrol edilmiş ücretsiz proxy’lerle.
- **[Ülke](docs/start/connect.tr.md).** En hızlı olanı veya listedekilerden istediğiniz.
- **[Kendi proxy’niz](docs/start/own-proxy.tr.md).** Satıcının gönderdiği satırı yapıştırın ve **Denetle ve bağlan** düğmesine basın.
- **[Sunucu çalışmazsa](docs/start/connect.tr.md),** uygulama çalışan bir sonrakine geçer. Ücretsiz sunuculara izin verdiyseniz sıradaki onlardan biri olabilir.
- **[Tüm bilgisayar veya tarayıcı](docs/start/whole-computer.tr.md).** Tek anahtarla tüm programlar VPN’e bağlanır. Bu seçenek kapalıyken VPN tarayıcıya ve çoğu programa hizmet eder.
- **[Hangi siteler](docs/start/whole-computer.tr.md).** Tümü, yalnızca listenizdekiler veya listenizdekiler hariç tümü; örneğin bankanız.
- **[Mutlaka açılması gereken siteler](docs/start/connect.tr.md).** En çok sekiz site yazın. Uygulama, hepsini açan bir yol üzerinden bağlanır.
- **[Adresimi her zaman gizle](docs/start/connect.tr.md).** Uygulama sunucusuz yolları atlar. **Tüm bilgisayar** kapalıysa tarayıcıdaki aramalar ve bazı programlar yine VPN’i atlayabilir.
- **[Bağlantı kesilince çevrimdışı kal](docs/start/whole-computer.tr.md).** Başlangıçta kapalıdır. Tarayıcıdaki siteler VPN’i atlayıp açılmak yerine VPN’i bekler. Tüm programlar için **Tüm bilgisayar** seçeneğini de açın.
- **[Yeniden başlatınca yeniden bağlanır](docs/start/connect.tr.md)** seçeneği için **Bilgisayar açıldığında bağlan** kutusunu işaretleyin. **Tüm bilgisayar** açıksa **Bağlan** düğmesine kendiniz basın: sistem her seferinde izin ister.
- **[Saatin yanındaki menü](docs/start/connect.tr.md)** Mac’te bulunur. Windows’ta önce **Gelişmiş mod**, ardından **Nasıl çalışır → Arka plan katmanı → Sistem tepsisi simgesini göster** seçeneklerini açıp **Uygula** düğmesine basın.
- **[Sunucusuz site açma](docs/start/site-does-not-open.tr.md).** Uygulama site adını parçalara ayırıp yollar; bazı engeller bu adı fark etmez.
- **[Telegram](docs/start/telegram.tr.md).** Mesajları sunucusuz ve başka yerde hesap açmadan geri getirir.
- **[Şifreli DNS](docs/manual.en.md#open).** Uygulama site adreslerini korumalı bir kanaldan sorar. Orada yanıt alamazsa eskisi gibi ağınıza sorar.
- **[Başka bir adres](docs/manual.en.md#open).** Başka bir sunucu seçin veya modeminiz, mobil proxy'niz ya da bulut sunucunuz için yeni bir adres alın.
- **[Bir site neden açılmıyor?](docs/start/site-does-not-open.tr.md).** Adresi yazın; nedeni sade bir dille ve yardımcı olabilecek bir düğmeyle görün.

### Android

- **[Telefonda da aynı düğme](docs/start/phone-android.tr.md).** Bilgisayar ve hesap gerektirmeyen kendi uygulamamız.
- **[Ülkeler](docs/start/phone-android.tr.md).** En hızlı olanı veya sizin seçtiğiniz.
- **[VPN’i hangi uygulamalar kullanıyor?](docs/start/phone-android.tr.md).** Banka ve diğer uygulamaları VPN dışında bırakın.
- **[Kendi proxy’niz](docs/start/phone-android.tr.md).** Satıcının gönderdiği satırı yapıştırın veya kodu tarayın.
- **[Bir site açılmıyor mu?](docs/start/phone-android.tr.md)** Telefon nedeni kendi bulur.
- **[Yakınınızla paylaşın](docs/start/without-internet.tr.md).** İnternet olmasa bile uygulamayı telefondan telefona aktarın.

Android uygulaması Android 10 ve 14 yüklü emülatörlerde denendi ve gerçek bir telefonda bağlantı kurdu. Gerçek engellemelerin olduğu bir ağda henüz denenmedi.

<p><img src="docs/assets/screenshots/open/android-on.webp" alt="Telefonda Workbench VPN: bağlı, ülke ve hız bilgileri" width="30%"> <img src="docs/assets/screenshots/open/android-countries.webp" alt="Workbench VPN, Ülkeler sayfası: çubuklar her ülkenin ne kadar hızlı yanıt verdiğini gösteriyor" width="30%"> <img src="docs/assets/screenshots/open/android-own-proxy.webp" alt="Workbench VPN, Kendi proxy’m sayfası: Denetle ve bağlan düğmesi" width="30%"></p>

### iPhone: üç yol

- **[Kendinize ait bir şey olmadan](docs/start/phone-iphone.tr.md).** Bilgisayar ücretsiz sunucuları bulur ve telefona kendini yenileyen bir liste verir.
- **[Uygulama olmadan](docs/start/phone-iphone.tr.md).** iPhone, aynı Wi-Fi üzerinden bilgisayarınızla internete çıkar.
- **[Kendi proxy’nizle](docs/start/phone-iphone.tr.md).** Bilgisayarınızdaki bir kodu taradıktan sonra telefon bilgisayar olmadan çalışır.

Bu yollar gerçek bir iPhone olmadan denendi.

### Yapay zekâ hizmetleri

- **[Gerçek bir kontrol](docs/start/ai-services.tr.md).** ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney ve Mistral: adresinizi ve ülkenizi kabul ediyorlar mı?
- **[Yol bul ve bağlan](docs/start/ai-services.tr.md).** İhtiyacınız olan hizmetleri işaretleyin; uygulama hepsinin kabul ettiği bir adres arar.

### Yalnızca izin verilen sitelerin açıldığı ağlar

- Ağınızın böyle olup olmadığını **[öğrenin](docs/start/allowed-sites-only.tr.md).** Şimdilik uygulama yalnızca bir ülkenin izin verilen sitelerini biliyor. Elle nasıl test edeceğinizi kılavuzda görebilirsiniz.
- **[Yedek hazırlayın](docs/start/allowed-sites-only.tr.md).** Ağ hâlâ açıkken uygulama, hiçbir şey indirilemeyen gün için çalışan 200 sunucuya kadar kaydeder.

Böyle bir ağdan çıkış yolu garanti edilemez. Operatöre ve bölgeye bağlıdır, günden güne değişir.

### Başkaları için

- **[Uygulamayı internet olmadan aktarın](docs/start/without-internet.tr.md).** USB bellekle, Wi-Fi üzerinden veya ekrandaki kodlarla.
- **[Parolayla korunan dosya](docs/start/without-internet.tr.md).** Çalışan sunucular tek bir korumalı dosyada yanınızda gider.
- **[Telefonu bağlayın](docs/start/phone-iphone.tr.md)**; QR kodu kullanın.

### Proxy’ler

- **[Ücretsiz listeler](docs/start/find-free-proxies.tr.md).** Başlangıçta 112 herkese açık liste etkin; kendi listenizi de ekleyebilirsiniz.
- **[Kendi proxy’lerinizi farklı biçimlerde ekleyin](docs/start/own-proxy.tr.md).** Bir satır, tablo, satıcı mesajı veya bağlantı yapıştırın.
- **[Ücretsiz proxy’ler üzerinden VPN](docs/start/free-proxies-vpn.tr.md).** Uygulama, siteleriniz proxy üzerinden açıldığında bağlanır.
- **[Sitelerinizde kontrol](docs/start/check-my-list.tr.md).** Gerçek istekler, istediğiniz sıklıkta ve beklediğiniz yanıtla.
- Her proxy’nin **[ülkesi, hızı ve yanıt süresi](docs/speed-test.md).**
- **[Adres iletimi](docs/manual.en.md#check).** Proxy’nin kendi adresinizi siteye aktarıp aktarmadığını görün.
- **[Sahte sertifikalar](docs/start/free-proxies-vpn.tr.md).** Kontrol edilen sitenin sertifikasını değiştirdiği anlaşılan proxy devre dışı bırakılır.
- **[Nedenler](docs/manual.en.md#check).** Her başarısızlık açıklanır: yanıt yok, parola yanlış, site reddetti ve diğerleri.
- **[Geçmiş](docs/manual.en.md#check).** Önceki kontroller saklanır; hangi proxy’lerin dayandığını görebilirsiniz.
- **[Zamanlama](docs/schedule-cli.md).** Uygulama, ev sunucusunda da belirlediğiniz saatlerde yeniden kontrol eder.
- **[Ücretli hesaplar](docs/provider-adapters.md).** Sağlayıcınızın listesini yükleyin, sağlayıcıları kendi sitelerinizde karşılaştırın.
- **[Ev yönlendiricinizde kolay kullanım](docs/start/find-free-proxies.tr.md).** Yönlendirici yeni bağlantıları reddederse arama yavaşlayıp yeniden dener.

<a href="docs/start/find-free-proxies.tr.md"><img src="docs/assets/screenshots/open/quick-start-found.webp" alt="Uygulama çalışan proxy’leri bulmuş ve Kopyala düğmesini gösteriyor" width="100%"></a>

### Programlarınız için tek adres

- **[Tek adres](docs/start/one-address.tr.md),** `127.0.0.1:8899` ile kullanıcı adı ve parola kullanır, HTTP ve SOCKS5 bağlantılarını alır ve her bağlantının arkasına çalışan bir proxy koyar.
- **[Otomatik değişim](docs/exit-rotation.md)** seçeneğini açınca bağlantı koptuğunda veya birkaç dakikada bir proxy değişir. Bir https:// sitesi açılmıyorsa **Şimdi değiştir** düğmesine basın veya betiğinizden değişiklik isteyin.
- **[Kendi ve ücretli proxy’leriniz](docs/exit-rotation.md)** de kullanılır; ücretliler için günlük sınır vardır.
- **[Mobil proxy’ler](docs/exit-rotation.md).** Uygulama sağlayıcının bağlantısını çağırır ve yeni adresi bekler.
- **[Adresi sabit tutun](docs/manual.en.md#gateway).** Girişteki oturum adı, belirlediğiniz süre boyunca aynı proxy’yi kullanır.
- **[Gruplar](docs/group-ports.md).** Bir ülke için bir bağlantı noktası, başka bir iş için diğer bağlantı noktası.
- **[Ev ağınız](docs/manual.en.md#gateway).** Diğer cihazlar adresi parolayla kullanabilir.

### Dışa aktarma

- **[Dosyalar](docs/manual.en.md#export).** TXT, CSV, JSON, proxychains listesi, PAC dosyası veya kendi biçiminiz.
- **[Antidetect tarayıcıları](docs/antidetect.md).** AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin ve Kameleo.
- **[Clash ve sing-box](docs/manual.en.md#export).** Bu istemciler için hazır profiller.
- **[Kendi IPv6 aralığınız](docs/ipv6-prefix.md).** Kiralık tek sunucu, her bağlantıda yeni adres kullanan bir proxy’ye dönüşür.

### Otomasyon

- **[API](docs/api.md).** Yerel HTTP üzerinden kontrol başlatın ve sonuçları okuyun.
- **[MCP](docs/mcp-status.md).** Yapay zekâ ajanları için yerel sunucu. Daha fazlasına izin verene kadar yalnızca okur.
- **[n8n](docs/n8n.md).** Topluluk düğümleri: `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Sunucu veya NAS üzerinde kontroller, API ve gateway.
- **[GitHub Action](docs/github-action.md).** Tests a list of proxies, or your own proxy server, in a repository and makes a badge with real numbers.
- Chrome ve Firefox için **[tarayıcı eklentisi](docs/browser-extension.md)**. [Home Assistant](docs/home-assistant.md), [Grafana](docs/group-metrics.md) ve [Crawlee](docs/crawlee.md) için de hazır dosyalar var.
- **[Komut satırı](docs/guide.md).** Neredeyse her şey terminalde de çalışır: Python paketiyle `proxy-workbench --help`, Windows yükleyicisiyle `proxy-workbench-cli --help`.

### Kolaylık ve gizlilik

- **12 dil,** koyu ve açık tema.
- **[Uygulama kendini günceller](docs/auto-update.md)**: önce dosyayı kontrol ederek GitHub’dan günceller. Mac’te son adımı siz tamamlarsınız; Android onay isteyebilir. Bu özelliği kapatabilirsiniz.
- **Hesap gerekmez** ve kullanım istatistiği tutulmaz.
- **[Bağlantılarınız ve sonuçlarınız bilgisayarınızda kalır](docs/privacy.md),** ayarlarla birlikte tek bir klasörde.
- **[Başka bilgisayara taşıyın](docs/start/new-computer.tr.md).** Uygulamayı kapatıp tüm veri klasörünü kendiniz kopyalayın. Yerleşik kopyalama özelliği VPN bağlantılarınızı, kendi sunucularınızı ve kayıtlı proxy’leri almaz.

### Deneyimli kullanıcılar için

- **[Kendi sunucunuzu bağlayın](docs/start/i-have-a-key.tr.md).** Bağlantılar ve abonelikler: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard ve AmneziaWG.
- **[Yeni sunucuyu baştan kurun](docs/start/own-server.tr.md).** Debian veya Ubuntu yüklü bir sunucu kiralayın. Uygulama yapılacak değişiklikleri gösterir ve kurulumu tamamlar.
- **[İnternetinizi paylaşın](docs/start/help-relatives.tr.md).** Yakınınız, belirlediğiniz günlük sınırla bilgisayarınız üzerinden internete çıkar.
- **[Kendi giriş sunucunuz](docs/start/own-entry-server.tr.md).** Yedi adım; daha fazla ödeme yapmadan önce adres kontrol edilir.
- **[Tor](docs/start/connect.tr.md).** Bilgisayarınızda Tor Browser gerekir. Tor’u engelleyen ağlar için köprüleri vardır.
- **[Cloudflare WARP](docs/start/connect.tr.md).** Cloudflare koşullarını kabul edince uygulama sizin için ücretsiz bir bağlantı alır.
- **[Psiphon](docs/manual.en.md#open).** Kendi getirdiğiniz Psiphon konsol istemcisiyle ve ayar dosyasıyla çalışır.
- **[Başka hiçbir yol işe yaramadığında](docs/manual.en.md#open).** DNS üzerinden tünel veya aramalar için bir sunucu (TURN).
- **[Yabancıların Tor’a erişmesine yardım edin](docs/manual.en.md#open).** Bilgisayarınız seçtiğiniz saatlerde şifreli trafiği aktarır.
- **[Operatörünüzde neyin çalıştığını bildirin](docs/manual.en.md#open).** Göndermeden önce okuyabileceğiniz, kişisel veri içermeyen bir metin.

Başlamak için bunların hiçbirine gerek yok. Önce tek düğmeyi deneyin.

<a id="where-it-works"></a>

## Where it works

There is no table yet. It appears when at least five people have written about the same kind of network in one country.

**[Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml)**: four choices, two minutes. What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

## İhtiyacınıza göre kılavuzlar

Nereden başlayacağınızdan emin değil misiniz? [Dört soruyla doğru sayfaya ulaşın](docs/start/choose.tr.md).

- **Siteleri açın:** [bu bilgisayarda](docs/start/connect.tr.md) · [Android’de](docs/start/phone-android.tr.md) · [iPhone’da](docs/start/phone-iphone.tr.md) · [kendi proxy’niz üzerinden](docs/start/own-proxy.tr.md) · [yapay zekâ hizmetleri](docs/start/ai-services.tr.md) · [Telegram](docs/start/telegram.tr.md) · [tüm bilgisayarda](docs/start/whole-computer.tr.md)
- **Proxy’ler:** [ücretsiz olanları bulun](docs/start/find-free-proxies.tr.md) · [üzerlerinden bağlanın](docs/start/free-proxies-vpn.tr.md) · [listeyi kontrol edin](docs/start/check-my-list.tr.md) · [program için tek adres](docs/start/one-address.tr.md) · [betikler, yapay zekâ ajanları, n8n](docs/start/api-mcp-n8n.tr.md)
- **Uygulamayı birine verin:** [internet olmadan](docs/start/without-internet.tr.md)
- **Sorun:** [çalışmıyor](docs/start/it-does-not-work.tr.md) · [bir site açılmıyor](docs/start/site-does-not-open.tr.md) · [yalnızca birkaç site açılıyor](docs/start/allowed-sites-only.tr.md) · [yeni bilgisayara taşıma](docs/start/new-computer.tr.md) · [uygulamayı kaldırma](docs/start/remove-the-app.tr.md)
- **Deneyimli kullanıcılar için:** [kendi sunucunuz](docs/start/i-have-a-key.tr.md) · [yeni sunucu](docs/start/own-server.tr.md) · [kendi giriş sunucunuz](docs/start/own-entry-server.tr.md) · [internetinizi paylaşın](docs/start/help-relatives.tr.md)

[Kullanım kılavuzu](docs/manual.en.md) · [Tüm belgeler](https://davidvoitenko.github.io/proxy-workbench/guides.tr.html) · [Web sitesi](https://davidvoitenko.github.io/proxy-workbench/)

## Başlamadan önce bilmeniz gerekenler

- Her ağda çalışan bir yol yoktur. Uygulama birkaç yol dener; bazen hiçbiri işe yaramaz.
- Projenin kendi sunucuları yoktur ve bir şey satmaz. Ücretsiz sunucular ve proxy’ler yabancılara aittir: bunlar üzerinden parola girmeyin veya bankanızı açmayın.
- VPN, adresinizi sitelerden gizler; sunucunun sahibinden gizlemez.
- Bir kontrolün başarılı olması, o sitenin o anda açıldığını gösterir.
- VPN ve engellenen sitelerle ilgili yasalar ülkeden ülkeye değişir. Sizin için geçerli olanları öğrenin.
- Android uygulaması Android 10 ve 14 yüklü emülatörlerde denendi ve gerçek bir telefonda bağlantı kurdu. Gerçek engellemelerin olduğu bir ağda henüz denenmedi.
- Bilgisayardaki VPN gerçek bir çekirdek, gerçek bir Ubuntu sunucusu ve gerçek Tor ağıyla denendi; gerçek engellemelerin olduğu bir ağda ise henüz denenmedi. [Neler denendi](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Gizlilik

Hesap, kullanım analizi veya otomatik hata raporu yok. Bağlantılarınız ve sonuçlarınız bilgisayarınızda kalır.<br>
Bağlandığınız siteler, sunucular ve proxy’ler isteklerinizi görür. [Nelerin nerede saklandığı](docs/privacy.md)

## Geliştiriciler için

Python 3.11 ve sonrası, yerel web arayüzü ve yerel Android uygulaması. [Kodun düzeni ve testler](CONTRIBUTING.tr.md) · [API](docs/api.md) · [MCP](docs/mcp-status.md) · [Planlar](docs/next.tr.md) · [Değişiklik günlüğü](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

<a id="help"></a>

## Help in 5 minutes

What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

- **1 minute.** [Vote for what comes next](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): press the arrow beside an idea.
- **2 minutes.** [Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): the country, the kind of network and what helped.
- **5 minutes.** [Correct a clumsy phrase](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) in your language.
- **5 minutes.** [Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) of free proxies or servers that you have found or keep yourself.
- **Without a GitHub account.** Send the [link to the website](https://davidvoitenko.github.io/proxy-workbench/) to somebody who needs it. Votes and answers on GitHub need an account, the app does not.

Ülkenizde neyin çalıştığını, neyin çalışmadığını anlatın: istediğiniz dilde [Tartışmalar](https://github.com/DavidVoitenko/proxy-workbench/discussions). Kod yazmak ister misiniz? Dosyaları ve sonucu nasıl kontrol edeceğinizi belirten bir [başlangıç görevi](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) seçin. Adımlar [CONTRIBUTING.md](CONTRIBUTING.tr.md) dosyasında.

Yardım eden herkese teşekkürler:

<a href="https://github.com/olaf6630"><img src="https://avatars.githubusercontent.com/u/218727472?s=96&amp;v=4" alt="olaf6630" title="olaf6630" width="48" height="48"></a>
<a href="https://github.com/MuhammadArsalanSiddique"><img src="https://avatars.githubusercontent.com/u/354846928?s=96&amp;v=4" alt="MuhammadArsalanSiddique" title="MuhammadArsalanSiddique" width="48" height="48"></a>
<a href="https://github.com/offline20"><img src="https://avatars.githubusercontent.com/u/125842988?s=96&amp;v=4" alt="offline20" title="offline20" width="48" height="48"></a>
<a href="https://github.com/nextammy"><img src="https://avatars.githubusercontent.com/u/211279635?s=96&amp;v=4" alt="nextammy" title="nextammy" width="48" height="48"></a>
<a href="https://github.com/Thejas10042001"><img src="https://avatars.githubusercontent.com/u/124007430?s=96&amp;v=4" alt="Thejas10042001" title="Thejas10042001" width="48" height="48"></a>
<a href="https://github.com/sapeyasapeya-create"><img src="https://avatars.githubusercontent.com/u/369740036?s=96&amp;v=4" alt="sapeyasapeya-create" title="sapeyasapeya-create" width="48" height="48"></a>
<a href="https://github.com/Ayuush2444"><img src="https://avatars.githubusercontent.com/u/100771119?s=96&amp;v=4" alt="Ayuush2444" title="Ayuush2444" width="48" height="48"></a>
<a href="https://github.com/m7wr"><img src="https://avatars.githubusercontent.com/u/191619217?s=96&amp;v=4" alt="m7wr" title="m7wr" width="48" height="48"></a>
<a href="https://github.com/gravion-ux"><img src="https://avatars.githubusercontent.com/u/257365443?s=96&amp;v=4" alt="gravion-ux" title="gravion-ux" width="48" height="48"></a>
<a href="https://github.com/epangar"><img src="https://avatars.githubusercontent.com/u/27685802?s=96&amp;v=4" alt="epangar" title="epangar" width="48" height="48"></a>
<a href="https://github.com/techkayacodes"><img src="https://avatars.githubusercontent.com/u/74741855?s=96&amp;v=4" alt="techkayacodes" title="techkayacodes" width="48" height="48"></a>
<a href="https://github.com/Preethikka12"><img src="https://avatars.githubusercontent.com/u/228422776?s=96&amp;v=4" alt="Preethikka12" title="Preethikka12" width="48" height="48"></a>
<a href="https://github.com/sapeya-dev"><img src="https://avatars.githubusercontent.com/u/371130022?s=96&amp;v=4" alt="sapeya-dev" title="sapeya-dev" width="48" height="48"></a>
<a href="https://github.com/vishwajeetbedse"><img src="https://avatars.githubusercontent.com/u/224478983?s=96&amp;v=4" alt="vishwajeetbedse" title="vishwajeetbedse" width="48" height="48"></a>
<a href="https://github.com/wilsonccccc"><img src="https://avatars.githubusercontent.com/u/6146503?s=96&amp;v=4" alt="wilsonccccc" title="wilsonccccc" width="48" height="48"></a>
<a href="https://github.com/dantebo3010"><img src="https://avatars.githubusercontent.com/u/307646199?s=96&amp;v=4" alt="dantebo3010" title="dantebo3010" width="48" height="48"></a>
<a href="https://github.com/ds0008"><img src="https://avatars.githubusercontent.com/u/174370393?s=96&amp;v=4" alt="ds0008" title="ds0008" width="48" height="48"></a>
<a href="https://github.com/Pushkar-33"><img src="https://avatars.githubusercontent.com/u/311401442?s=96&amp;v=4" alt="Pushkar-33" title="Pushkar-33" width="48" height="48"></a>

## Lisans

[MIT](LICENSE). Android uygulamasının kendi lisansı vardır: [GPL-3.0](native/android-vpn/LICENSE).
