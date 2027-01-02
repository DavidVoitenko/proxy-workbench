---
layout: guide
lang: tr
title: "iPhone’da sunucuyu otomatik değiştiren VPN"
description: "Ücretsiz bir uygulamaya profili bir kez ekleyin. Uygulama bundan sonra listeyi kendisi günceller ve çalışan bir sunucuya geçer."
entrance: open
order: 14.05
---

# iPhone’da sunucuyu otomatik değiştiren VPN

[English](iphone-auto-switch.md)

Ücretsiz bir sunucu her an yanıt vermeyi bırakabilir. Profilimizi eklerseniz uygulama, önceden kontrol edilmiş en fazla 48 sunucu arasından seçim yapar. Sunucuları kontrol eder ve yanıt veren birine geçer. Profil kendiliğinden güncellenir.

## Bilgisayardan

**Telefon ve diğer cihazlar → iPhone ve Apple TV → Sunucuyu otomatik değiştiren VPN** bölümünü açın. iPhone veya iPad’e ücretsiz sing-box uygulamasını yükleyin. İlk seferde uygulamayı açıp **Install Network Extension** seçeneğine dokunun. Ardından **New Profile → Scan QR Code** seçeneğini seçin. [Kodu iPhone veya iPad’de tarayın](phone-iphone.tr.md), profili kaydedin ve isterseniz [Apple TV’ye aktarın](apple-tv.tr.md). Mac’te **Bağlantıyı kopyala** düğmesine basın ve bağlantıyı Remote türünde bir profile yapıştırın. Kurulumdan sonra bilgisayar kapalı olabilir.

## Kurulum

Safari’de [iPhone için VPN sayfasını](https://proxyworkbench.com/iphone.tr.html) açın.

1. **sing-box uygulamasını App Store’dan yükle** düğmesine dokunun. Uygulama zaten yüklüyse sonraki adıma geçin.
2. **Tüm ülkeler** seçili kalsın veya **Ülke seç** düğmesine dokunun. Önce **sing-box uygulamasına ekle**, ardından **Aç** düğmesine dokunun ve içe aktarmayı onaylayın. sing-box’ta **Import**, ardından **Create** düğmesine dokunun.
3. İlk seferde sing-box’ta **Install Network Extension**, ardından **İzin Ver** düğmesine dokunun ve iPhone parolanızı girin. Yeni profili seçin ve ▶︎ düğmesine dokunun. Kurulum sayfasında **VPN’i kontrol et** düğmesine dokunun.

Belirli siteler için farklı ülkeler seçmek veya reklamları engellemek ister misiniz? 2. adımda **Tüm ülkeler** seçili kalsın. **Ek ayarlı profil** kutusunu işaretleyin. Bu seçenek başlangıçta kapalıdır. Sayfa GitHub’daki listeyi kontrol eder. Profil yoksa standart profil seçili kalır. Standart profile dönmek için işareti kaldırın.

Karing, Hiddify veya Clash Mi’yi de seçebilirsiniz. Düğmede uygulamanın adı görünür. Ek ayarlı profil sing-box ve Clash Mi’de kullanılabilir.

## Profili değiştirmeden ayarları değiştirme

sing-box 1.14’te **Groups** bölümünü, Clash Mi’de proxy gruplarını açın. Eski adresteki standart profil değişmedi. Ek ayarlı profili kullandığınızda uygulama daha fazla sunucuyu kontrol eder ve VPN üzerinden GitHub’dan reklam adreslerinin listesini indirir. Listeye erişilemiyorsa profil ilk açılışta çalışmayabilir.

- **Ülke**. Başlangıçta **En hızlı** seçilidir. Her bayrak o ülkede en az iki sunucu olduğunu gösterir. Uygulama bunlardan birini seçer. Ülke adları artık profilin dilinde görünür. Güncellemeden sonra eski ülke kodunun yerine **En hızlı** seçilmişse ülkeyi adıyla seçin. Site grupları da **Diğerleri gibi** ayarına dönebilir.
- **Siteler**. YouTube, Instagram ve Facebook, TikTok, X, Telegram, ChatGPT ve diğer yapay zekâlar, filmler ve videolar, müzik ve oyunlar için ayrı gruplar vardır. Bir ülke seçin veya **Diğerleri gibi** seçeneğine dönün.
- **Reklam ve izleme**. Başlangıçta **Göster** seçilidir. Listedeki adreslere bağlanılmasını önlemek için **Engelle** seçeneğini seçin. Videoya eklenmiş reklamlar yine de oynatılabilir.
- **Bankalar ve mağazalar**. Başlangıçta **VPN ile** seçilidir. Burada veya bir site grubunda **Doğrudan** seçeneğini seçerseniz ilgili siteler IP adresinizi görür. Listeler yalnızca bilinen alan adlarını kapsar. Diğer adresler ve IP adresiyle bağlanan uygulamalar VPN’i kullanmaya devam eder.
- **Çift koruma** başlangıçta kapalıdır. sing-box ana ekranında **Mode** bölümünü veya Clash Mi’de **Çift koruma** grubunu açın. Bu özelliği açtığınızda yeni bağlantılar farklı ülkelerdeki iki sunucudan geçer. Ülke seçimi ve doğrudan bağlantı istisnaları geçici olarak devre dışı kalır. sing-box’ta reklam engelleme de duraklar. Uygun bir sunucu çifti bulunana kadar siteler yüklenmez. Sunucuların aynı kişiye ait olup olmadığına dair işaretler ararız ancak her sunucunun sahibini doğrulayamayız.

Modu değiştirdikten sonra mevcut bağlantıları kapatıp siteyi yeniden açın. İlk ayarlara dönmek için çift korumayı kapatın ve her grupta ilk seçeneği seçin. Ek kontrolleri ve liste indirmelerini durdurmak için standart profile dönün.

## VPN’i otomatik açma

sing-box’ta **Settings** → **On Demand Rules** bölümünü açın ve **Always On** seçeneğini belirleyin. iPhone uykudan çıktığında ve ağ değiştiğinde VPN’i yeniden açar. [VPN’i otomatik başlatma](iphone-auto-vpn.tr.md) kılavuzuna bakın.

## Bilmeniz gerekenler

- VPN açıkken sunucuyla bağlantı kesilirse bağlantı yeniden kurulana kadar siteler yüklenmez. Yalnızca **Doğrudan** olarak ayarladığınız siteler buna istisnadır.
- Wi-Fi ağınızdaki yazıcıya ve televizyona erişmeye devam edebilirsiniz.
- Sunucuları tanımadığınız kişiler yönetir. Bu kişiler hangi siteleri açtığınızı görür. Bu sunucular üzerinden parola girmeyin veya bankacılık işlemi yapmayın. Uygulamaları başka geliştiriciler hazırlamıştır.

## Çalışmazsa

- **Ülke aynı mı?** Sunucu kendi ülkenizde olabilir. sing-box’ta profili ve VPN anahtarını kontrol edin. Başka bir ülke seçip **VPN’i kontrol et** düğmesine tekrar dokunun.
- **İnternet yok mu?** Bir Wi-Fi ağına bağlanın veya hücresel veriyi açın ve **VPN’i kontrol et** düğmesine dokunun.
- **Liste bir günden eski mi?** **Listeyi güncelle** düğmesine dokunun ve sing-box’ta profili yenileyin.
- **Düğmeye dokununca hiçbir şey açılmadı.** Önce uygulamayı yükleyin, sonra tekrar dokunun.
- **Sayfa listeyi yüklemiyor.** Sayfanın altındaki **Düğme çalışmadı mı?** bölümünü açın ve profil adresini kendiniz kopyalayıp uygulamaya yapıştırın.
- **Uygulamada eski sunucular görünüyor.** sing-box’ta profili açın ve **Auto Update** seçeneğini etkinleştirin.

Bu adresler yalnızca tüm ülkeleri içeren normal profil içindir. Tek bir ülke veya ek ayarlı profil için önce seçiminizi yapın, sonra kurulum sayfasındaki bağlantıyı kopyalayın.

sing-box, Karing ve Hiddify için profil adresi `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json`, Clash Mi içinse `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml`.

Ayrıca bkz. [Bilgisayarsız iPhone VPN kurulumu](iphone-without-computer.tr.md) · [Ücretsiz iPhone uygulamaları](iphone-apps.tr.md).

Durdurmak için sing-box’ta VPN’i kapatın. Yeniden bağlanırsa VPN ayarlarında **İstek Üzerine Bağlan** seçeneğini kapatın.

[Proxy Workbench’i Ana Ekran’a ekle](iphone-home-screen.tr.md) · [Uygulama ve App Store olmadan](iphone-built-in-vpn.tr.md) · [Telegram](iphone-telegram.tr.md)

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
