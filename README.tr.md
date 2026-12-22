<!-- Generated. Edit packaging/readme/tr.yml and run python packaging/readme/build.py -->

<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp"><img src="docs/assets/hero-light.webp" alt="Parlak bir yola açılan bahçe kapısı; ışık saçan bir küre, büyük yuvarlak güç düğmeli bir dizüstü bilgisayar ve telefon" width="100%"></picture>

# Proxy Workbench

**Ücretsiz VPN ve proxy’ler, tek uygulamada. Tek düğme, hesap gerekmez.**

**Bağlan** düğmesine basın: uygulama çalışan bir yol bulur, kendisi bağlanır ve engellenen siteler tarayıcıda açılır.

Windows · macOS · Linux · Android · App Store’dan uygulamayla iPhone

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=version&amp;color=0f9d6b" alt="version" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=downloads&amp;color=0f9d6b" alt="downloads" height="20"></a> <a href="LICENSE"><img src="https://img.shields.io/static/v1?label=license&amp;message=MIT&amp;color=0f9d6b" alt="license" height="20"></a>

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

GitHub does not open for somebody? [Pass the app on without internet](docs/start/without-internet.tr.md).

<p align="center"><a href="docs/start/connect.tr.md"><img src="docs/assets/screenshots/open/connected.webp" alt="İnternet sayfası: ülke ve büyük yuvarlak düğmeyle bağlantı durumu" width="76%"></a> <a href="docs/start/phone-android.tr.md"><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN on a phone: Connected, the country and the speed" width="21%"></a></p>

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

| What it can do | On the computer | On an Android phone |
| --- | --- | --- |
| Open blocked sites with one button | ✓ | ✓ |
| Choose the country | ✓ | ✓ |
| Connect through your own proxy | ✓ | ✓ |
| Leave the bank outside the VPN | ✓ | ✓ |
| Find out why a site does not open | ✓ | ✓ |
| Find a way that AI services accept | ✓ |  |
| Bring Telegram back without a server | ✓ |  |
| Keep a reserve of servers for networks where only approved sites open | ✓ | ✓ |
| Find free proxies and check them on your sites | ✓ |  |
| One address for programs, with changing proxies behind it | ✓ |  |
| Pass the app on without internet | ✓ | ✓ |
| Connect again after a restart | ✓ | ✓ |
| Update itself | ✓ | ✓ |
| API, MCP, n8n and Docker | ✓ |  |

### Bilgisayarınızda VPN

- **[Tek düğme](docs/start/connect.tr.md).** Uygulama çalışan bir yol arar: sunucusuz, ücretsiz sunucular üzerinden veya kontrol edilmiş ücretsiz proxy’lerle.
- **[Ülke](docs/start/connect.tr.md).** En hızlı olanı veya listedekilerden istediğiniz.
- **[Kendi proxy’niz](docs/start/own-proxy.tr.md).** Satıcının gönderdiği satırı yapıştırın ve **Denetle ve bağlan** düğmesine basın.
- **[Sunucu çalışmazsa](docs/start/connect.tr.md),** uygulama çalışan bir sonrakine geçer.
- **[Tüm bilgisayar veya yalnızca tarayıcı](docs/start/whole-computer.tr.md).** VPN’i hangi programların kullanacağına siz karar verirsiniz.
- **[Hangi siteler](docs/start/whole-computer.tr.md).** Tümü, yalnızca listenizdekiler veya listenizdekiler hariç tümü; örneğin bankanız.
- **[Mutlaka açılması gereken siteler](docs/start/connect.tr.md).** En çok sekiz site yazın. Uygulama, hepsini açan bir yol üzerinden bağlanır.
- **[Adresimi gizle](docs/start/connect.tr.md).** Uygulama, sitelerin kendi adresinizi gördüğü yolları atlar.
- **[Bağlantı kesilince çevrimdışı kal](docs/start/whole-computer.tr.md).** Başlangıçta kapalıdır. Tarayıcıdaki siteler VPN’i atlayıp açılmak yerine VPN’i bekler. Tüm programlar için **Tüm bilgisayar** seçeneğini de açın.
- **[Yeniden başlatınca yeniden bağlanır](docs/start/connect.tr.md)** seçeneği için **Bilgisayar açıldığında bağlan** kutusunu işaretleyin. **Tüm bilgisayar** açıksa **Bağlan** düğmesine kendiniz basın: sistem her seferinde izin ister.
- **[Saatin yanındaki menü](docs/start/connect.tr.md)** Mac’te bulunur. Windows’ta önce **Gelişmiş mod**, ardından **Nasıl çalışır → Arka plan katmanı → Sistem tepsisi simgesini göster** seçeneklerini açıp **Uygula** düğmesine basın.
- **[Sunucusuz site açma](docs/start/site-does-not-open.tr.md).** Uygulama site adını parçalara ayırıp yollar; bazı engeller bu adı fark etmez.
- **[Telegram](docs/start/telegram.tr.md).** Mesajları sunucusuz ve başka yerde hesap açmadan geri getirir.
- **[Şifreli DNS](docs/manual.en.md#open).** Ağ, aradığınız sitelerin adreslerini okuyamaz veya değiştiremez.
- **[Başka bir adres](docs/manual.en.md#open).** Başka bir sunucu seçin veya modeminiz, mobil proxy'niz ya da bulut sunucunuz için yeni bir adres alın.
- **[Bir site neden açılmıyor?](docs/start/site-does-not-open.tr.md).** Adresi yazın; nedeni sade bir dille ve yardımcı olabilecek bir düğmeyle görün.

### Android

- **[Telefonda da aynı düğme](docs/start/phone-android.tr.md).** Bilgisayar ve hesap gerektirmeyen kendi uygulamamız.
- **[Ülkeler](docs/start/phone-android.tr.md).** En hızlı olanı veya sizin seçtiğiniz.
- **[VPN’i hangi uygulamalar kullanıyor?](docs/start/phone-android.tr.md).** Banka ve diğer uygulamaları VPN dışında bırakın.
- **[Kendi proxy’niz](docs/start/phone-android.tr.md).** Satıcının gönderdiği satırı yapıştırın veya kodu tarayın.
- **[Bir site açılmıyor mu?](docs/start/phone-android.tr.md)** Telefon nedeni kendi bulur.
- **[Yakınınızla paylaşın](docs/start/without-internet.tr.md).** İnternet olmasa bile uygulamayı telefondan telefona aktarın.

Yeni; gerçek bir telefonda henüz denenmedi.

<p><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN on a phone: Connected, the country and the speed" width="30%"> <img src="docs/assets/screenshots/open/android-countries.webp" alt="Workbench VPN: the page Countries, bars show how fast each one answers" width="30%"> <img src="docs/assets/screenshots/open/android-own-proxy.webp" alt="Workbench VPN: the page My own proxy with the button Check and connect" width="30%"></p>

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
- **[Sahte sertifikalar](docs/start/free-proxies-vpn.tr.md).** Sitenin sertifikasını değiştiren proxy devre dışı bırakılır.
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
- **[Browser extension](docs/browser-extension.md)** for Chrome and Firefox. There are ready files for [Home Assistant](docs/home-assistant.md), [Grafana](docs/group-metrics.md) and [Crawlee](docs/crawlee.md) too.
- **[Komut satırı](docs/guide.md).** Neredeyse her şey terminalde de çalışır: Python paketiyle `proxy-workbench --help`, Windows yükleyicisiyle `proxy-workbench-cli --help`.

### Kolaylık ve gizlilik

- **12 dil,** koyu ve açık tema.
- **[The app updates itself](docs/auto-update.md)** from GitHub and checks the file first. On a Mac the last step is yours, and Android may ask you to confirm. You can turn this off.
- **Hesap gerekmez** ve kullanım istatistiği tutulmaz.
- **[Her şey sizde kalır](docs/privacy.md).** Bağlantılar, ayarlar ve sonuçlar bilgisayarınızdaki tek bir klasördedir.
- **[Başka bilgisayara taşıyın](docs/start/new-computer.md).** Uygulamayı kapatıp tüm veri klasörünü kendiniz kopyalayın. Uygulamanın kopyalama özelliği VPN bağlantılarınızı, kendi sunucularınızı ve kayıtlı proxy’leri almaz.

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

## İhtiyacınıza göre kılavuzlar

Nereden başlayacağınızdan emin değil misiniz? [Dört soruyla doğru sayfaya ulaşın](docs/start/choose.tr.md).

- **Siteleri açın:** [bu bilgisayarda](docs/start/connect.tr.md) · [Android’de](docs/start/phone-android.tr.md) · [iPhone’da](docs/start/phone-iphone.tr.md) · [kendi proxy’niz üzerinden](docs/start/own-proxy.tr.md) · [yapay zekâ hizmetleri](docs/start/ai-services.tr.md) · [Telegram](docs/start/telegram.tr.md) · [tüm bilgisayarda](docs/start/whole-computer.tr.md)
- **Proxy’ler:** [ücretsiz olanları bulun](docs/start/find-free-proxies.tr.md) · [üzerlerinden bağlanın](docs/start/free-proxies-vpn.tr.md) · [listeyi kontrol edin](docs/start/check-my-list.tr.md) · [program için tek adres](docs/start/one-address.tr.md) · [betikler, yapay zekâ ajanları, n8n](docs/start/api-mcp-n8n.tr.md)
- **Uygulamayı birine verin:** [internet olmadan](docs/start/without-internet.tr.md)
- **Trouble:** [it does not work](docs/start/it-does-not-work.tr.md) · [a site does not open](docs/start/site-does-not-open.tr.md) · [only a few sites open](docs/start/allowed-sites-only.tr.md) · [move to a new computer](docs/start/new-computer.md) · [remove the app](docs/start/remove-the-app.md)
- **Deneyimli kullanıcılar için:** [kendi sunucunuz](docs/start/i-have-a-key.tr.md) · [yeni sunucu](docs/start/own-server.tr.md) · [kendi giriş sunucunuz](docs/start/own-entry-server.tr.md) · [internetinizi paylaşın](docs/start/help-relatives.tr.md)

[Kullanım kılavuzu](docs/manual.en.md) · [Tüm belgeler](https://davidvoitenko.github.io/proxy-workbench/guides.tr.html) · [Web sitesi](https://davidvoitenko.github.io/proxy-workbench/)

## Başlamadan önce bilmeniz gerekenler

- Her ağda çalışan bir yol yoktur. Uygulama birkaç yol dener; bazen hiçbiri işe yaramaz.
- Projenin kendi sunucuları yoktur ve bir şey satmaz. Ücretsiz sunucular ve proxy’ler yabancılara aittir: bunlar üzerinden parola girmeyin veya bankanızı açmayın.
- VPN, adresinizi sitelerden gizler; sunucunun sahibinden gizlemez.
- Bir kontrolün başarılı olması, o sitenin o anda açıldığını gösterir.
- VPN ve engellenen sitelerle ilgili yasalar ülkeden ülkeye değişir. Sizin için geçerli olanları öğrenin.
- The Android app was tested in an emulator with Android 10 and 14 and connected on one real phone. Nobody has tried it yet in a network with real blocking.
- VPN gerçek bir çekirdek, gerçek bir Ubuntu sunucusu ve gerçek Tor ağıyla denendi. Gerçek engellemelerin olduğu bir ağda veya gerçek telefonda henüz denenmedi. [Neler denendi](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Gizlilik

Hesap, kullanım analizi veya otomatik hata raporu yok. Bağlantılarınız ve sonuçlarınız bilgisayarınızda kalır.<br>
Bağlandığınız siteler, sunucular ve proxy’ler isteklerinizi görür. [Nelerin nerede saklandığı](docs/privacy.md)

## Geliştiriciler için

Python 3.11 ve sonrası, yerel web arayüzü ve yerel Android uygulaması. [Kodun düzeni ve testler](CONTRIBUTING.tr.md) · [API](docs/api.md) · [MCP](docs/mcp-status.md) · [Planlar](docs/next.tr.md) · [Değişiklik günlüğü](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## Nasıl katkıda bulunabilirsiniz

Did the app help you? Put a star at the top of this page: that way other people find it too.

Ülkenizde neyin çalıştığını, neyin çalışmadığını anlatın: istediğiniz dilde [Tartışmalar](https://github.com/DavidVoitenko/proxy-workbench/discussions). Kod yazmak ister misiniz? Dosyaları ve sonucu nasıl kontrol edeceğinizi belirten bir [başlangıç görevi](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) seçin. Adımlar [CONTRIBUTING.md](CONTRIBUTING.tr.md) dosyasında.

Yardım eden herkese teşekkürler:

[![Katkıda bulunanlar](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## Lisans

[MIT](LICENSE). Android uygulamasının kendi lisansı vardır: [GPL-3.0](native/android-vpn/LICENSE).
