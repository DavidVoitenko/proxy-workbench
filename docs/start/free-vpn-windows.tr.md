---
layout: guide
lang: tr
title: "Windows için kayıtsız ücretsiz VPN"
description: "Proxy Workbench'i Windows 10 veya 11'e hesap ve reklam olmadan kurun, dosyayı doğrulayın ve tek düğmeyle bağlanın."
entrance: open
order: 61
---

# Windows için kayıtsız ücretsiz VPN

[English](free-vpn-windows.md)

Proxy Workbench, Windows 10 ve 11 (64 bit) için hesap, reklam ve belge istemeyen ücretsiz, açık kaynaklı bir VPN’dir. **Bağlan** düğmesine basın; uygulama çalışan bir sunucu veya proxy ararken tarayıcı ayarlarınızın kolayca geri yüklenmesini sağlar.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.tr.html">Proxy Workbench’i indir</a></p>

## Windows’ta nasıl bağlanılır

1. **Ayarlar → Sistem → Hakkında → Sistem türü** bölümünü açın. [İndirme sayfasında](https://proxyworkbench.com/download.tr.html), x64 işlemci için `windows-x64` içeren dosyayı seçin. ARM için sürümde varsa `windows-arm64` dosyasını seçin. ARM üzerinde Windows 11, x64 sürümünü öykünme yoluyla da çalıştırabilir; ARM üzerinde Windows 10 çalıştıramaz.
2. Tam o dosya için [SHA-256 değerini kontrol edin](../program/download-warnings.md). Sonu `setup.exe` ile biten yükleyiciyi kendi kullanıcı hesabınızdan çalıştırın. Önerilen klasörü olduğu gibi bırakın. Kurulum yönetici izni gerektirmez. İsterseniz [tek komutla da yükleyebilirsiniz](connect.tr.md#one-command).
3. Proxy Workbench’i açın, soldan **İnternet** bölümünü seçin ve **Bağlan** düğmesine basın.
4. Ücretsiz sunucularla ilgili ilk açılış notunu okuyun: bunları yabancılar işletir ve hangi siteleri açtığınızı görür. **Anladım, bağlanın** düğmesine basın ya da bunları atlamak için **Yalnızca başkalarının sunucuları olmadan** seçeneğini seçin.
5. **Bağlandınız** veya **Açık, sunucusuz** yazısının görünmesini bekleyin. Tarayıcı dışındaki uygulamalar için [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini açın. İşiniz bittiğinde **Bağlantıyı kes** düğmesine basın.

Ücretsiz sunucular yabancılara aittir: herkese açık sayfalar ve video için uygundur, parola, bankacılık veya iş belgeleri için değildir ([Ne kadar güvenli?](is-it-safe.tr.md)). Kaynak kodu AGPL-3.0-only lisansı altında açıktır.

## Windows SmartScreen neden yükleyici hakkında uyarıyor?

SmartScreen, imzasız bir program için “Bilinmeyen yayıncı” uyarısı gösterebilir. Sağlama toplamı eşleşiyorsa, kaynağa güveniyorsanız ve tek uyarı bilinmeyen yayıncı hakkındaysa **Daha fazla bilgi → Yine de çalıştır** seçeneğini seçin ([neden uyarır](../program/download-warnings.md#if-your-system-warns-about-a-download)). Antivirüsünüz bir tehdit adı gösterirse durun ve [uyarıyı kontrol edin](../program/download-warnings.md). Korumanızı açık tutun.

## Kurmadan ZIP dosyasını çalıştırma

**Tümünü ayıkla** seçeneğini seçin ve çıkarılan klasördeki `proxy-workbench-gui.exe` dosyasını açın. Mihomo arşivi dahil tüm dosyaları bir arada tutun. Programı ZIP dosyasının içinden açmaya çalışırsanız önce dosyaları çıkarmanızı ister. Varsayılan olarak ZIP ve yüklü uygulama, geçerli Windows kullanıcısının `%LOCALAPPDATA%\proxy-workbench` klasöründeki verilerini paylaşır. Başka bir kullanıcı ayrı bir profil için kendi Windows hesabıyla oturum açabilir.

Verileri programın yanında tutmak ister misiniz? İlk çalıştırmadan önce ZIP dosyasını OneDrive dışındaki özel bir yerel klasöre çıkarın. O klasörde PowerShell açın ve `.\proxy-workbench-cli.exe --portable` komutunu çalıştırın. Artık ayarlarınız da bu klasörde tutulur; klasörü gizli tutun. OneDrive dosyaları yalnızca çevrimiçi saklıyorsa ZIP dosyasının tamamını indirin ve boş bir yerel klasöre yeniden çıkarın.

## Güncelleme veya kaldırma

Tarayıcı sekmesini kapatmak uygulamayı durdurmaz. Güncellemeden önce çalışmanızı kaydedin ve **Bağlantıyı kes** düğmesine basın. Kurulum programı uygulamayı kapatmayı sorarsa **Evet** güncellemeyi sürdürür, **Hayır** uygulamayı çalışır halde bırakır. İsterseniz **Başlat → Quit Proxy Workbench** seçeneğini de seçebilirsiniz. Açık terminallerdeki komutların bitmesini bekleyin.

**Ayarlar → Uygulamalar** bölümünden kaldırırken sunucularınızı ve ayarlarınızı korumak istiyorsanız verileri silme sorusuna **Hayır** yanıtını verin. Onları da silmek için önce [bilgisayar ayarlarınızı geri yükleyin ve verilerinizi silin](remove-the-app.tr.md). ZIP kopyası için ardından çıkarılan klasörü silebilirsiniz.

## Windows 7’de veya Smart App Control ile çalışıyor mu?

Windows 7 yüklü eski bir bilgisayar, aynı ev ağındaki daha yeni bir bilgisayarın paylaştığı bağlantıyı kullanabilir ([Windows 7 kılavuzu](windows-7.tr.md)). Smart App Control imzasız uygulamayı engellerse korumayı açık tutun ve başka bir bilgisayar veya [Android telefon](phone-android.tr.md) kullanın.

## Yalnızca tek bir Windows programını VPN’den geçirebilir miyim?

Evet. **Tüm yöntemler ve ayarlar → Bağlantıdan geçecek siteleri seçin → Programlar** bölümünde **Yalnızca bu programlar VPN üzerinden** seçeneğini seçin, programı ekleyin ve **Tüm bilgisayar, tüm programlar (VPN)** seçeneğini açın ([ayrıntılar](one-program.tr.md)).

## İşe yaramadıysa

- **Antivirüs `mihomo-` ile başlayan bir dosyayı siliyor.** [Dosya adını ve uyarıyı](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) kontrol edin. Antivirüs korumasını açık tutun.
- **Yalnızca tarayıcı VPN’i kullanıyor.** [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini açın ve Windows izin iletişim kutusunu onaylayın.
- **Uyku modundan veya Wi-Fi değişikliğinden sonra.** Ağın bağlanmasını bekleyin ve **İnternet** bölümündeki durumu kontrol edin. Ağ oturum açmanızı isterse uygulamanın yönergelerini izleyin. Sorun giderirken bağlantı koparsa kesme ayarını açık tutun.
- **Çökme veya elektrik kesintisinden sonra internet yok.** Oturumu kapattığınızda, bilgisayarı yeniden başlattığınızda veya kapattığınızda uygulama önceki proxy’yi kendiliğinden geri koyar. Çökme veya elektrik kesintisinden sonra aynı kopyayı aynı Windows hesabıyla yeniden açın; uygulama bağlantınızın önceki proxy’sini geri yüklemeyi dener. Kurtarma uyarısı gösterirse **Kurtarmayı kontrol et** seçeneğini seçin ve **Önceki ayarları geri yükle** düğmesine basmadan önce ayarları gözden geçirin. Proxy’yi başka bir program değiştirdiyse [VPN sonrası interneti düzelt](fix-internet.tr.md) sayfasını açın ve **İncele** düğmesine basın; bu hiçbir şeyi değiştirmez. Uygulama artık bilgisayarınızda değil mi? Windows’ta **Ayarlar → Ağ ve internet → Proxy → Proxy sunucusu kullan** yolunu açın. Oradaki adres `127.0.0.1` ise proxy’yi kapatın.
- **Uygulama Windows ile başlamıyor.** Görev Yöneticisi’nde kapatmış olsanız bile uygulamada [oturum açıldığında başlatma](../program/windows-login.md) ayarını yeniden açın.
- **İş proxy’si ve IPv6.** Şirket ayarlarını ve IPv6’yı olduğu gibi bırakın. Bir ilke veya yapılandırma betiği proxy’yi yönetiyorsa bu ağda VPN’i nasıl kullanacağınızı yöneticinize sorun.
- **Siteler Windows’ta açılıyor ama WSL 2’de açılmıyor.** Windows 11 derleme 22621 veya sonraki sürümlerde [WSL 2 ayarlarını](fix-internet.tr.md#4-wsl-2-ve-docker) ayrı olarak uygulayıp **Geri al** düğmesiyle geri alabilirsiniz. Her iki değişiklikten sonra çalışmanızı kaydedip WSL’i yeniden başlatın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
