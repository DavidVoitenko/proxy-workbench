<!-- Generated. Edit packaging/readme/tr.yml and run python packaging/readme/build.py -->

<div align="center">

<sub><a href="../../README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <b>Türkçe</b> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

<img src="../assets/icon.png" alt="" width="88">

# Proxy Workbench

### Ücretsiz VPN ve proxy’ler, tek uygulamada.<br>Tek düğme, hesap gerekmez.

VPN: one button looks for a live server and connects when pages open through it.

Proxies: the app knows 112 public lists and keeps only the proxies that answer now.

Windows, macOS, Linux and Android. An iPhone connects through a computer.

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=s%C3%BCr%C3%BCm&amp;color=0f9d6b" alt="sürüm" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=indirme&amp;color=0f9d6b" alt="indirme" height="20"></a> <a href="#license"><img src="https://img.shields.io/static/v1?label=lisans&amp;message=MIT%20%C2%B7%20GPL-3.0&amp;color=0f9d6b" alt="lisans" height="20"></a>

<a href="https://davidvoitenko.github.io/proxy-workbench/start/connect.tr.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/connected-dark.tr.webp"><img src="../assets/screenshots/readme/connected-light.tr.webp" alt="İnternet sayfası: ülke ve büyük yuvarlak düğmeyle bağlantı durumu" width="410"></picture></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.tr.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/quick-start-found-dark.tr.webp"><img src="../assets/screenshots/readme/quick-start-found-light.tr.webp" alt="Uygulama çalışan proxy’leri bulmuş ve Kopyala düğmesini gösteriyor" width="410"></picture></a>

<sub>The app with example data.</sub>

<a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk"><img src="../assets/buttons/android.svg" height="44" alt="Download for Android"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe"><img src="../assets/buttons/windows.svg" height="44" alt="Download for Windows"></a> <a href="#download"><img src="../assets/buttons/mac.svg" height="44" alt="Choose the file for a Mac"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage"><img src="../assets/buttons/linux.svg" height="44" alt="Download for Linux"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.tr.html"><img src="../assets/buttons/iphone.svg" height="44" alt="Connect an iPhone, step by step"></a>

<sub>The files have no publisher signature yet: [how to check and open them](#check-the-file).</sub>

[Try it in the browser](https://davidvoitenko.github.io/proxy-workbench/demo.html?lang=tr) · [Is it safe?](#know) · [Everything it can do](#everything) · [Guides](#guides)

</div>

> Why free? The servers belong to other people, the project has none of its own. Do not type passwords or open your bank through them.

<a id="free-vpn"></a>

## Free VPN

1. Uygulamayı açın ve **İnternet** bölümünü seçin.
2. **Bağlan** düğmesine basın. Uygulama, ücretsiz başkalarının sunucularını kullanmak için bir kez izin ister.
3. **Bağlandınız** veya **Açık, sunucusuz** yazısını bekleyin, ardından siteyi açın.

[Adım adım bağlantı kılavuzu](https://davidvoitenko.github.io/proxy-workbench/start/connect.tr.html)

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.tr.html"><img src="../assets/screenshots/readme/android-on.webp" alt="Telefonda Workbench VPN: bağlı, ülke ve hız bilgileri" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.tr.html"><img src="../assets/screenshots/readme/android-countries.webp" alt="Workbench VPN, Ülkeler sayfası: çubuklar her ülkenin ne kadar hızlı yanıt verdiğini gösteriyor" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.tr.html"><img src="../assets/screenshots/readme/android-own-proxy.webp" alt="Workbench VPN, Kendi proxy’m sayfası: Denetle ve bağlan düğmesi" width="31%"></a><br><sub>The same button on an Android phone.</sub></p>

<a id="free-proxies"></a>

## Free proxies

1. **Test** bölümünü seçip kontrol edebileceğiniz bir site yazın veya alanı boş bırakın.
2. **Bul** düğmesine basın. Uygulama yalnızca o siteyi gerçekten açan proxy’leri tutar.
3. **Kopyala** düğmesine basın ya da programınıza proxy’leri kendi değiştiren tek bir adres verin.

20 working proxies were found in 4 to 5 seconds, version 3.3.3 took 10 to 31 (our measurement on a home connection).

On an Android phone: **More → Free proxies → Find proxies**.

[Proxy bulma kılavuzu](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.tr.html)

<a id="know"></a>

## Başlamadan önce bilmeniz gerekenler

| You use | Açtığınız siteleri kim görür? | Uygun olduğu işler |
| --- | --- | --- |
| **Başkalarının ücretsiz sunucuları**<br><sub>Ücretsiz</sub> | Sunucuyu işleten tanımadığınız biri. Ücretsiz proxy kullanıyorsanız veya sunucu yoksa internet sağlayıcınız da görür | Siteler, haberler ve videolar. Parola ve banka işlemleri için uygun değil<br>**Never:** passwords and the bank |
| **Kendi proxy’niz**<br><sub>Satıcının belirlediği ücret</sub> | Satıcı ve internet sağlayıcınız | Günlük kullanım, sabit adres ve seçtiğiniz ülke<br>**Never:** passwords without HTTPS |
| **Kendi sunucunuz, deneyimli kullanıcılar için**<br><sub>Hosting şirketine ödenen küçük sunucu kirası</sub> | Hosting şirketi adresleri görebilir ve ödemeyi kimin yaptığını bilir | Günlük kullanım, e-posta, iş ve ailenizle paylaşım<br>**Never:** giving its link to strangers |

Your address is not always hidden. If the screen says **On, without a server**, sites see your real one. [Always hide my address](https://davidvoitenko.github.io/proxy-workbench/start/connect.tr.html) rules that out. [Who sees what, in full](https://davidvoitenko.github.io/proxy-workbench/start/is-it-safe.html)<sup>EN</sup>

<details>
<summary><b>What else to know</b></summary>

- Her ağda çalışan bir yol yoktur. Uygulama birkaç yol dener; bazen hiçbiri işe yaramaz.
- When everything but a few sites is closed for you, nobody gets out, and neither does this app.
- The owner of a free server or proxy can read and change pages without HTTPS.
- VPN ve engellenen sitelerle ilgili yasalar ülkeden ülkeye değişir. Sizin için geçerli olanları öğrenin.

Hesap, kullanım analizi veya otomatik hata raporu yok. Bağlantılarınız ve sonuçlarınız bilgisayarınızda kalır. Bağlandığınız siteler, sunucular ve proxy’ler isteklerinizi görür. [Nelerin nerede saklandığı](../privacy.md)<sup>EN</sup>

</details>

<details>
<summary><b>How to check us</b></summary>

- GitHub builds the files from this code and signs a record of it: `gh attestation verify FILE --repo DavidVoitenko/proxy-workbench`.
- More than 18 000 automated tests run on Windows, macOS and Linux. [See the runs](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/ci.yml)
- Found a weakness? Tell us [privately](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), not in a public issue.

Inside is [Mihomo v1.19.35](https://github.com/MetaCubeX/mihomo), the open-source program that carries the VPN. An installation with pip, or Docker, downloads it at the first connection, about 20 MB.

</details>

<a id="download"></a>

## 4.0.0 sürümünü indirin

<a id="check-the-file"></a>

<details>
<summary>Windows veya macOS dosya için uyarı mı veriyor? Nasıl kontrol edip açabilirsiniz</summary>

Mac ve Windows için 4.0.0 derlemelerinin yayıncı imzası yoktur. Bu yüzden sistem uyarı verir. Önce dosyanın değiştirilmediğini kontrol edin: 64 karakterlik SHA-256 değeri, [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) dosyasındakiyle aynı olmalı. Sağlama değeri yoksa veya farklıysa **dosyayı açmayın**. Değerlerin aynı olması yayıncıyı doğrulamaz.

`FILE` yerine dosyanın adını yazın:

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[Sisteminiz uyardığında ne yapmalı: adım adım](../program/download-warnings.md#if-your-system-warns-about-a-download)<sup>EN</sup>. Hangi Mac sizde? Apple menüsündeki **Bu Mac Hakkında** bölümünde işlemci veya çip yazar. Güncelliyor musunuz? Önce [verilerinizin bir kopyasını alın](../program/storage.md#move-to-another-computer)<sup>EN</sup>: uygulamayı kapatıp tüm veri klasörünü kendiniz kopyalayın. Uygulamanın kopyalama özelliği VPN bağlantılarınızı, kendi sunucularınızı ve kayıtlı proxy’leri almaz.

</details>

| Sistem | İndir |
| --- | --- |
| **Android** 10 veya sonrası (ARM64, çoğu telefon) | [Download Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [How to install, step by step](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.tr.html) · [TV, old phone, Chromebook](../phone/personal-vpn-android.md#which-file-to-take)<sup>EN</sup> |
| **iPhone** | [Uygulamamıza gerek kalmadan üç bağlantı yolu](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.tr.html) |
| **Windows** (x64, çoğu bilgisayar) | [Yükleyici](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [Taşınabilir ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, Apple işlemcili (M1 ve sonrası) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, Intel işlemcili | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Python 3.11 veya sonrası olan her sistem | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Kurulum](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#install) |

[Tüm indirmeler](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Kaynak kodu](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

Did it help? A star on the [project page](https://github.com/DavidVoitenko/proxy-workbench) makes the app easier to find. Everybody can see who gave one.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="../assets/buttons/star.svg" height="44" alt="Star"></a>

Birinin GitHub’a erişimi yok mu? [Uygulamayı internet olmadan ulaştırın](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.tr.html).

---

<a id="everything"></a>

# Yapabildikleri

## Simple

| Function | <sub>Bilgisayarda</sub> | <sub>Android telefonda</sub> |
| --- | :---: | :---: |
| Engellenen siteleri tek düğmeyle açın | ✓ | ✓ |
| Ülkeyi seçin | ✓ | ✓ |
| Hızı, adresin ne kadar güvenilir olduğunu ve VPN dışına bir şey çıkıp çıkmadığını kontrol edin | ✓ | ✓ |
| Kendi proxy’niz üzerinden bağlanın | ✓ | ✓ |
| Yapay zekâ hizmetlerinin kabul ettiği bir yol bulun | ✓ | ✓ |
| Ücretsiz proxy bulun ve kendi sitelerinizde kontrol edin | ✓ | ✓ |
| Bir sitenin neden açılmadığını öğrenin | ✓ | ✓ |
| Bankanızı VPN dışında bırakın | ✓ | ✓ |
| Yalnızca ihtiyacınız olan siteleri açan sunucuyla bağlanın | ✓ | ✓ |
| Arka arkaya iki sunucu kullanın; hiçbiri hem sizi hem sitelerinizi görmesin | ✓ | ✓ |
| Sahte site gösteren sunucuyu durdurun, şifresiz sayfaları o sunucudan uzak tutun | ✓ | ✓ |
| Bağlıyken reklamları ve izleyicileri engelleyin | ✓ | ✓ |
| Oyunların ve aramaların bağlanıp bağlanmadığını öğrenin | ✓ | ✓ |
| Yalnızca izin verilen sitelerin açıldığı ağlar için sunucu yedeği tutun | ✓ | ✓ |
| Uygulamayı internet olmadan ulaştırın | ✓ | ✓ |
| Yeniden başlatınca yeniden bağlanın | ✓ | ✓ |
| Android TV veya Google TV’li televizyonlarda kendi uygulamamız | – | ✓ |
| Sunucusuz Telegram’ı yeniden kullanın | ✓ | – |
| Bulunmak istemediğiniz ülkeleri devre dışı bırakın | ✓ | – |
| Oyun konsolu, televizyon veya yönlendirici bağlayın | ✓ | – |
| Check proxies on your own site | ✓ | – |
| Uygulamayı kaldırmadan önce tüm ayarları sıfırlayın | ✓ | – |

The same and more, each function with its guide:

<details>
<summary><b>Bilgisayarınızda VPN</b> · <b>19</b></summary>

- [Tek düğme](https://davidvoitenko.github.io/proxy-workbench/start/connect.tr.html). Uygulama çalışan bir yol arar: sunucusuz, ücretsiz sunucular üzerinden veya kontrol edilmiş ücretsiz proxy’lerle.
- [Country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>. The fastest one, or any country of the free lists: the app looks for a server there and checks that sites really see that country.
- [Leave out countries](../vpn/internet-connection.md)<sup>EN</sup> where you do not want to be, for example your own.
- [Speed and a clean address](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>. One button shows the speed, how sites see the address and whether anything goes past the VPN.
- [Kendi proxy’niz](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.tr.html). Satıcının gönderdiği satırı yapıştırın ve **Denetle ve bağlan** düğmesine basın.
- [Sunucu çalışmazsa](https://davidvoitenko.github.io/proxy-workbench/start/connect.tr.html), uygulama çalışan bir sonrakine geçer. Ücretsiz sunuculara izin verdiyseniz sıradaki onlardan biri olabilir.
- [Tüm bilgisayar veya tarayıcı](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.tr.html). Tek anahtarla tüm programlar VPN’e bağlanır. Bu seçenek kapalıyken VPN tarayıcıya ve çoğu programa hizmet eder.
- [A console, a TV or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>. The computer gives a PlayStation, a Switch or a TV an address, and a router a file.
- [Hangi siteler](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.tr.html). Tümü, yalnızca listenizdekiler veya listenizdekiler hariç tümü; örneğin bankanız.
- [Programs without the VPN](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup>. Choose the file of the program itself: Snap, Flatpak and AppImage do not work this way. On a Mac with macOS 27 list the sites instead.
- [Block ads and trackers](../vpn/internet-connection.md)<sup>EN</sup>. Off at first. Ads inside videos may stay.
- [Adresimi her zaman gizle](https://davidvoitenko.github.io/proxy-workbench/start/connect.tr.html). Uygulama sunucusuz yolları atlar. **Tüm bilgisayar** kapalıysa tarayıcıdaki aramalar ve bazı programlar yine VPN’i atlayabilir.
- [Protection from strangers’ servers](../vpn/strangers-servers.md)<sup>EN</sup>. A free server that swaps a certificate or changes a page is dropped, and unencrypted pages do not go through it.
- [Double protection](../vpn/double-protection.md)<sup>EN</sup>. Two servers in a row in two countries: nobody on the way knows both you and your sites. It is slower.
- [Bağlantı kesilince çevrimdışı kal](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.tr.html). Başlangıçta kapalıdır. Tarayıcıdaki siteler VPN’i atlayıp açılmak yerine VPN’i bekler. Tüm programlar için **Tüm bilgisayar** seçeneğini de açın.
- [A message when the connection is lost](../vpn/internet-connection.md)<sup>EN</sup>, also while the page is closed.
- [Yeniden başlatınca yeniden bağlanır](https://davidvoitenko.github.io/proxy-workbench/start/connect.tr.html) seçeneği için **Bilgisayar açıldığında bağlan** kutusunu işaretleyin. **Tüm bilgisayar** açıksa **Bağlan** düğmesine kendiniz basın: sistem her seferinde izin ister.
- [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.tr.html). Mesajları sunucusuz ve başka yerde hesap açmadan geri getirir.
- [Bir site neden açılmıyor?](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.tr.html). Adresi yazın; nedeni sade bir dille ve yardımcı olabilecek bir düğmeyle görün.

</details>

<details>
<summary><b>Proxy’ler</b> · <b>8</b></summary>

- [Free lists](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.tr.html). **Find** reads 13 lists chosen for a quick start. Tick **All enabled sources** under **More settings**, and it reads all 112. You can add your own.
- [Kendi proxy’lerinizi farklı biçimlerde ekleyin](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.tr.html). Bir satır, tablo, satıcı mesajı veya bağlantı yapıştırın.
- [Ücretsiz proxy’ler üzerinden VPN](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.tr.html). Uygulama, siteleriniz proxy üzerinden açıldığında bağlanır.
- [Sitelerinizde kontrol](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.tr.html). Gerçek istekler, istediğiniz sıklıkta ve beklediğiniz yanıtla.
- [Response time](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup> of every proxy that works, with each search.
- [Country](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup> after one free download of the country database on the page **Sources**.
- [Speed and black lists](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> with the button **Check speed and cleanliness**. Or tick **Only fast** or **Only clean** before the search.
- [Nedenler](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Her başarısızlık açıklanır: yanıt yok, parola yanlış, site reddetti ve diğerleri.

</details>

<details>
<summary><b>Android</b> · <b>16</b></summary>

- [Telefonda da aynı düğme](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.tr.html). Bilgisayar ve hesap gerektirmeyen kendi uygulamamız.
- [Countries](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>. The fastest one or any country of the free lists.
- [Check the connection](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>. Speed, a clean address and leaks.
- [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.tr.html). The app looks for a server that ChatGPT, Claude, Gemini and others accept.
- [Free proxies](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.tr.html). Up to 30 that work now, by country. Copy them or connect through one.
- [VPN’i hangi uygulamalar kullanıyor?](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.tr.html). Banka ve diğer uygulamaları VPN dışında bırakın.
- [Kendi proxy’niz](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.tr.html). Satıcının gönderdiği satırı yapıştırın veya kodu tarayın.
- [Double protection](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.tr.html). Two servers in two countries: the first knows you and not the sites, the second the other way round.
- [Protection from strangers’ servers](../vpn/strangers-servers.md)<sup>EN</sup>. While you are connected the app goes on checking the certificates of well-known sites and drops a server that forges them.
- [Bir site açılmıyor mu?](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.tr.html) Telefon nedeni kendi bulur.
- [Sites that must open](../phone/phone-extras.md)<sup>EN</sup>. Name up to four, and the app takes only a server that opens them all.
- [Block ads and trackers](../phone/phone-extras.md)<sup>EN</sup>. The list comes with the app. Ads inside videos may stay.
- [Calls and games](../phone/phone-extras.md)<sup>EN</sup>. After connecting, the app says whether they get through this server.
- [A button in the quick settings](../phone/phone-extras.md)<sup>EN</sup>. One tap turns the VPN on and off.
- [Android TV and Google TV](../phone/other-devices.md#android-tv)<sup>EN</sup>. The same app, with the remote.
- [Yakınınızla paylaşın](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.tr.html). İnternet olmasa bile uygulamayı telefondan telefona aktarın.

</details>

<details>
<summary><b>iPhone: üç yol</b> · <b>3</b></summary>

- [Kendinize ait bir şey olmadan](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.tr.html). Bilgisayar ücretsiz sunucuları bulur ve telefona kendini yenileyen bir liste verir.
- [Uygulama olmadan](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.tr.html). iPhone, aynı Wi-Fi üzerinden bilgisayarınızla internete çıkar.
- [Kendi proxy’nizle](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.tr.html). Bilgisayarınızdaki bir kodu taradıktan sonra telefon bilgisayar olmadan çalışır.

</details>

<details>
<summary><b>Yapay zekâ hizmetleri</b> · <b>2</b></summary>

- [Gerçek bir kontrol](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.tr.html). ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney ve Mistral: adresinizi ve ülkenizi kabul ediyorlar mı?
- [Yol bul ve bağlan](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.tr.html). İhtiyacınız olan hizmetleri işaretleyin; uygulama hepsinin kabul ettiği bir adres arar.

</details>

<details>
<summary><b>Yalnızca izin verilen sitelerin açıldığı ağlar</b> · <b>2</b></summary>

- Ağınızın böyle olup olmadığını [öğrenin](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.tr.html). Şimdilik uygulama yalnızca bir ülkenin izin verilen sitelerini biliyor. Elle nasıl test edeceğinizi kılavuzda görebilirsiniz.
- [Yedek hazırlayın](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.tr.html). Ağ hâlâ açıkken uygulama, hiçbir şey indirilemeyen gün için çalışan 200 sunucuya kadar kaydeder.

Böyle bir ağdan çıkış yolu garanti edilemez. Operatöre ve bölgeye bağlıdır, günden güne değişir.

</details>

<details>
<summary><b>Başkaları için</b> · <b>3</b></summary>

- [Uygulamayı internet olmadan aktarın](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.tr.html). USB bellekle, Wi-Fi üzerinden veya ekrandaki kodlarla.
- [Parolayla korunan dosya](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.tr.html). Çalışan sunucular tek bir korumalı dosyada yanınızda gider.
- [Telefonu bağlayın](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.tr.html); QR kodu kullanın.

</details>

<details>
<summary><b>Kolaylık ve gizlilik</b> · <b>7</b></summary>

- 12 dil, koyu ve açık tema.
- [All tools on one page](../program/all-tools.md)<sup>EN</sup>, with a search for what you want to do.
- [Uygulama kendini günceller](../program/auto-update.md)<sup>EN</sup>: önce dosyayı kontrol ederek GitHub’dan günceller. Mac’te son adımı siz tamamlarsınız; Android onay isteyebilir. Bu özelliği kapatabilirsiniz.
- Hesap gerekmez ve kullanım istatistiği tutulmaz.
- [Bağlantılarınız ve sonuçlarınız bilgisayarınızda kalır](../privacy.md)<sup>EN</sup>, ayarlarla birlikte tek bir klasörde.
- [Başka bilgisayara taşıyın](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.tr.html). Uygulamayı kapatıp tüm veri klasörünü kendiniz kopyalayın. Yerleşik kopyalama özelliği VPN bağlantılarınızı, kendi sunucularınızı ve kayıtlı proxy’leri almaz.
- [Remove everything](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.tr.html). One button gives the computer its own settings back and checks that.

</details>

<a id="experts"></a>

## Deneyimli kullanıcılar için

You do not need this to begin.

<details>
<summary><b>Your own server, Tor and other ways</b> · <b>11</b></summary>

- [Kendi sunucunuzu bağlayın](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.tr.html). Bağlantılar ve abonelikler: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard ve AmneziaWG.
- [A safe VPN of your own](https://davidvoitenko.github.io/proxy-workbench/start/buy-own-vpn.html)<sup>EN</sup>. Which server to rent, where, what it costs and what to press after that.
- [Yeni sunucuyu baştan kurun](https://davidvoitenko.github.io/proxy-workbench/start/own-server.tr.html). Debian veya Ubuntu yüklü bir sunucu kiralayın. Uygulama yapılacak değişiklikleri gösterir ve kurulumu tamamlar.
- [İnternetinizi paylaşın](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.tr.html). Yakınınız, belirlediğiniz günlük sınırla bilgisayarınız üzerinden internete çıkar.
- [Kendi giriş sunucunuz](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.tr.html). Yedi adım; daha fazla ödeme yapmadan önce adres kontrol edilir.
- [Tor](../vpn/tor-and-warp.md)<sup>EN</sup>. On a computer it needs Tor Browser, on Android it is inside the app. With bridges for networks that block Tor.
- [Cloudflare WARP](../vpn/tor-and-warp.md)<sup>EN</sup>, on a computer and on Android, after you accept the terms of Cloudflare.
- [Psiphon](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Kendi getirdiğiniz Psiphon konsol istemcisiyle ve ayar dosyasıyla çalışır.
- [Başka hiçbir yol işe yaramadığında](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. DNS üzerinden tünel veya aramalar için bir sunucu (TURN).
- [Yabancıların Tor’a erişmesine yardım edin](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Bilgisayarınız seçtiğiniz saatlerde şifreli trafiği aktarır.
- [Operatörünüzde neyin çalıştığını bildirin](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Göndermeden önce okuyabileceğiniz, kişisel veri içermeyen bir metin.

</details>

<details>
<summary><b>The VPN in detail</b> · <b>5</b></summary>

- [Mutlaka açılması gereken siteler](https://davidvoitenko.github.io/proxy-workbench/start/connect.tr.html). En çok sekiz site yazın. Uygulama, hepsini açan bir yol üzerinden bağlanır.
- [Saatin yanındaki menü](https://davidvoitenko.github.io/proxy-workbench/start/connect.tr.html) Mac’te bulunur. Windows’ta önce **Gelişmiş mod**, ardından **Nasıl çalışır → Arka plan katmanı → Sistem tepsisi simgesini göster** seçeneklerini açıp **Uygula** düğmesine basın.
- [Sunucusuz site açma](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.tr.html). Uygulama site adını parçalara ayırıp yollar; bazı engeller bu adı fark etmez.
- [Şifreli DNS](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Uygulama site adreslerini korumalı bir kanaldan sorar. Orada yanıt alamazsa eskisi gibi ağınıza sorar.
- [Başka bir adres](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Başka bir sunucu seçin veya modeminiz, mobil proxy'niz ya da bulut sunucunuz için yeni bir adres alın.

</details>

<details>
<summary><b>Checks of proxies in detail</b> · <b>7</b></summary>

- [Many proxies of your own](../proxies/own-proxies.md)<sup>EN</sup>. Paste the whole list from the seller. The address can change every few minutes, and each browser profile can have one of its own.
- [Adres iletimi](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Proxy’nin kendi adresinizi siteye aktarıp aktarmadığını görün.
- [Sahte sertifikalar](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.tr.html). Kontrol edilen sitenin sertifikasını değiştirdiği anlaşılan proxy devre dışı bırakılır.
- [Geçmiş](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Önceki kontroller saklanır; hangi proxy’lerin dayandığını görebilirsiniz.
- [Zamanlama](../automation/schedule-cli.md)<sup>EN</sup>. Uygulama, ev sunucusunda da belirlediğiniz saatlerde yeniden kontrol eder.
- [Ücretli hesaplar](../proxies/provider-adapters.md)<sup>EN</sup>. Sağlayıcınızın listesini yükleyin, sağlayıcıları kendi sitelerinizde karşılaştırın.
- [Ev yönlendiricinizde kolay kullanım](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.tr.html). Yönlendirici yeni bağlantıları reddederse arama yavaşlayıp yeniden dener.

</details>

<details>
<summary><b>Programlarınız için tek adres</b> · <b>7</b></summary>

- [Tek adres](https://davidvoitenko.github.io/proxy-workbench/start/one-address.tr.html), `127.0.0.1:8899` ile kullanıcı adı ve parola kullanır, HTTP ve SOCKS5 bağlantılarını alır ve her bağlantının arkasına çalışan bir proxy koyar.
- [Otomatik değişim](../gateway/exit-rotation.md)<sup>EN</sup> seçeneğini açınca bağlantı koptuğunda veya birkaç dakikada bir proxy değişir. Bir https:// sitesi açılmıyorsa **Şimdi değiştir** düğmesine basın veya betiğinizden değişiklik isteyin.
- [Kendi ve ücretli proxy’leriniz](../gateway/exit-rotation.md)<sup>EN</sup> de kullanılır; ücretliler için günlük sınır vardır.
- [Mobil proxy’ler](../gateway/exit-rotation.md)<sup>EN</sup>. Uygulama sağlayıcının bağlantısını çağırır ve yeni adresi bekler.
- [Adresi sabit tutun](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>. Girişteki oturum adı, belirlediğiniz süre boyunca aynı proxy’yi kullanır.
- [Gruplar](../gateway/group-ports.md)<sup>EN</sup>. Bir ülke için bir bağlantı noktası, başka bir iş için diğer bağlantı noktası.
- [Ev ağınız](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>. Diğer cihazlar adresi parolayla kullanabilir.

</details>

<details>
<summary><b>Dışa aktarma</b> · <b>4</b></summary>

- [Dosyalar](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>. TXT, CSV, JSON, proxychains listesi, PAC dosyası veya kendi biçiminiz.
- [Antidetect tarayıcıları](../gateway/antidetect.md)<sup>EN</sup>. AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin ve Kameleo.
- [Clash ve sing-box](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>. Bu istemciler için hazır profiller.
- [Kendi IPv6 aralığınız](../gateway/ipv6-prefix.md)<sup>EN</sup>. Kiralık tek sunucu, her bağlantıda yeni adres kullanan bir proxy’ye dönüşür.

</details>

<details>
<summary><b>Otomasyon</b> · <b>7</b></summary>

- [API](../automation/api.md)<sup>EN</sup>. Yerel HTTP üzerinden kontrol başlatın ve sonuçları okuyun.
- [MCP](../automation/mcp-status.md)<sup>EN</sup>. Yapay zekâ ajanları için yerel sunucu. Daha fazlasına izin verene kadar yalnızca okur.
- [n8n](../automation/n8n.md)<sup>EN</sup>. Topluluk düğümleri: `n8n-nodes-proxy-workbench`.
- [Docker](../automation/docker.md)<sup>EN</sup>. Sunucu veya NAS üzerinde kontroller, API ve gateway.
- [A Linux server without a screen](../vpn/linux-server.md)<sup>EN</sup>. A VPN for the whole server over SSH, and a start together with the system.
- Chrome ve Firefox için [tarayıcı eklentisi](../automation/browser-extension.md)<sup>EN</sup>. [Home Assistant](../automation/home-assistant.md)<sup>EN</sup>, [Grafana](../gateway/group-metrics.md)<sup>EN</sup> ve [Crawlee](../automation/crawlee.md)<sup>EN</sup> için de hazır dosyalar var.
- [Komut satırı](../program/guide.md)<sup>EN</sup>. Neredeyse her şey terminalde de çalışır: Python paketiyle `proxy-workbench --help`, Windows yükleyicisiyle `proxy-workbench-cli --help`.

</details>

<details>
<summary><b>Why not just take a list from GitHub?</b></summary>

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.tr.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/proxies-dark.tr.webp"><img src="../assets/screenshots/readme/proxies-light.tr.webp" alt="The page Proxies: twenty addresses, each with its country, its kind and how fast it answers" width="100%"></picture></a><br><sub>Example data.</sub></p>

The addresses are the same, the app reads such lists too. The check is different.

|  | A ready-made list | The app |
| --- | --- | --- |
| **When** | When the file was made: minutes, hours or days ago | Now, after you press **Find** |
| **From where** | The computer of its author | Your computer and your network |
| **On what** | A site of the author’s choice, if any | The site that you type |
| **One dies** | Your script gets an error | The gateway takes the next one |

Many free proxies die within minutes. Search right before you need them.

**What you learn about every proxy**

- **With every search:** whether it opens your site, how fast it answers, and the reason when it fails.
- **With one more button,** **Check speed and cleanliness:** the speed in Mbit/s and whether black lists name the address.
- **After one free download:** the country of every proxy. The **Country database** is on the page **Sources**.
- **In Advanced mode:** whether the proxy passes your own address on, and whether public spam lists (DNSBL) name it.

</details>

<details>
<summary><b>For your script</b></summary>

```sh
# one checked proxy from the running app
curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'

# five proxies that open your site, then stop (Python package)
proxy-workbench run --url https://example.com/ --check-as-collected --want 5 --cancel-on-goal
```

Or enter one address, `127.0.0.1:8899`, and the app changes the proxies behind it. [How to do it](https://davidvoitenko.github.io/proxy-workbench/start/one-address.tr.html) · [API, MCP, n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.tr.html)

</details>

[Every single function, one line each](../program/functions.md)<sup>EN</sup>

<a id="guides"></a>

## İhtiyacınıza göre kılavuzlar

Nereden başlayacağınızdan emin değil misiniz? [Dört soruyla doğru sayfaya ulaşın](https://davidvoitenko.github.io/proxy-workbench/start/choose.tr.html).

Pages marked EN are in English.

- **Open sites:** [on this computer](https://davidvoitenko.github.io/proxy-workbench/start/connect.tr.html) · [on Android](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.tr.html) · [on an iPhone](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.tr.html) · [choose a country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup> · [through my own proxy](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.tr.html) · [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.tr.html) · [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.tr.html) · [for the whole computer](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.tr.html) · [one program](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup> · [a TV, a console or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>
- **Proxy’ler:** [ücretsiz olanları bulun](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.tr.html) · [üzerlerinden bağlanın](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.tr.html) · [listeyi kontrol edin](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.tr.html) · [program için tek adres](https://davidvoitenko.github.io/proxy-workbench/start/one-address.tr.html) · [betikler, yapay zekâ ajanları, n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.tr.html)
- **Uygulamayı birine verin:** [internet olmadan](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.tr.html)
- **Trouble:** [it does not work](https://davidvoitenko.github.io/proxy-workbench/start/it-does-not-work.tr.html) · [a site does not open](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.tr.html) · [is this server any good?](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> · [only a few sites open](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.tr.html) · [move to a new computer](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.tr.html) · [remove the app](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.tr.html)
- **For experienced people:** [a VPN of your own: what to buy](https://davidvoitenko.github.io/proxy-workbench/start/buy-own-vpn.html)<sup>EN</sup> · [your own server](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.tr.html) · [a new server](https://davidvoitenko.github.io/proxy-workbench/start/own-server.tr.html) · [your own entry server](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.tr.html) · [share your internet](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.tr.html)

[Kullanım kılavuzu](https://davidvoitenko.github.io/proxy-workbench/manual.en.html)<sup>EN</sup> · [Tüm belgeler](https://davidvoitenko.github.io/proxy-workbench/guides.tr.html) · [Web sitesi](https://davidvoitenko.github.io/proxy-workbench/index.tr.html)

<a id="where-it-works"></a>

## Where it works

No table yet: it needs five answers about the same kind of network in one country.

[Tell us about yours](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): four questions, two minutes. What you write on GitHub is public. If that can harm you, do not write.

<a id="help"></a>

## Help in 5 minutes

- **1 minute.** [Vote for what comes next](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): press the arrow beside an idea.
- **2 minutes.** [Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): the country, the kind of network and what helped.
- **5 minutes.** [Correct a clumsy phrase](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) in your language.
- **5 minutes.** [Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) of free proxies or servers that you have found or keep yourself.

Ülkenizde neyin çalıştığını, neyin çalışmadığını anlatın: istediğiniz dilde [Tartışmalar](https://github.com/DavidVoitenko/proxy-workbench/discussions). Kod yazmak ister misiniz? Dosyaları ve sonucu nasıl kontrol edeceğinizi belirten bir [başlangıç görevi](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) seçin. Adımlar [CONTRIBUTING.md](../contributing/CONTRIBUTING.tr.md) dosyasında.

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

## Geliştiriciler için

A service in Python on your own computer with a web page, data in SQLite, Mihomo for the VPN. The Android app is separate: Java and an engine in Go.

```mermaid
flowchart LR
  P["Web page<br>frontend/"] --> S["Local service<br>proxy_workbench/"]
  S --> D[("SQLite")]
  S --> L["Public lists"] --> C["Check on your sites"]
  S --> G["One address<br>127.0.0.1:8899"]
  S --> M["Mihomo"] --> I(("Internet"))
  A["Android app<br>native/android-vpn/"] --> I
```

Python 3.11 ve sonrası, yerel web arayüzü ve yerel Android uygulaması. [Kodun düzeni ve testler](../contributing/CONTRIBUTING.tr.md) · [API](../automation/api.md)<sup>EN</sup> · [MCP](../automation/mcp-status.md)<sup>EN</sup> · [Planlar](../development/next.tr.md) · [Değişiklik günlüğü](../../CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## What is where

- [`proxy_workbench`](../../proxy_workbench): The app for the computer, in Python
- [`frontend`](../../frontend): Its pages, before they are built
- [`native`](../../native): The Android app and the Mac app
- [`docs`](..): Guides, this website and the translations
- [`packaging`](../../packaging): How the files for download, the demo and this page are made
- [`integrations`](../../integrations): n8n, Home Assistant, Grafana, browsers and others
- [`examples`](../../examples): Files to copy and change
- [`tests`](../../tests): What runs before every version

<a id="license"></a>

## Lisans

Code of the program: [MIT](../../LICENSE). The Android app as a whole: [GPL-3.0](../../native/android-vpn/LICENSE), with the engine Mihomo inside. [All parts and their licences](../../THIRD_PARTY_NOTICES.md)
