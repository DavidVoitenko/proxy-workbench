---
layout: guide
lang: tr
title: "VPN'den nelerin geçeceğini seçin"
description: "Tüm bilgisayar mı yalnızca tarayıcı mı; tüm siteler mi yalnızca bazıları mı?"
entrance: open
order: 8
---

# VPN'den nelerin geçeceğini seçin

[English](whole-computer.md)

Başlangıçta VPN, tarayıcıyı ve programların çoğunu kapsar. Bazı programlar VPN'i kullanmaz ve eskisi gibi internete çıkar. Tek bir anahtarla tüm programları VPN'e alabilirsiniz.

**Gereken anahtar: Tüm bilgisayar**

## Tüm bilgisayar

1. Proxy Workbench'i açın ve soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Bağlan** düğmesine basın ve **Bağlandınız** yazısını bekleyin.
3. **Tüm yöntemler ve ayarlar** düğmesine basıp **Tüm bilgisayar** seçeneğini açın. **Açık, sunucusuz** yazıyor ve böyle bir anahtar mı göremiyorsunuz? Uygulama şu anda sunucusuz çalışıyor. **Bir sunucu üzerinden bağlanın** düğmesine basın, ardından **Tüm bilgisayar** seçeneğini açın. Her seferinde sunucu üzerinden bağlanmak için **Tüm yöntemler ve ayarlar → Bağlantıdan geçecek siteleri seçin** yolunu izleyin, **Adresimi her zaman gizle** seçeneğini işaretleyin, **Kaydet** düğmesine basın ve yeniden bağlanın.
4. Sistem izin ister. Mac veya Linux'ta parolanızı girin, Windows'ta **Evet** düğmesine basın. Windows hesabınızın yönetici yetkisi yoksa Windows bu bilgisayarın bir yöneticisinden parola ister. Parola olmadan da VPN tarayıcı için çalışmaya devam eder. Bu pencere sisteme aittir; uygulama parolanızı görmez.
5. Anahtarın altında **Tüm tarayıcılar ve uygulamalar** yazmasını bekleyin.

![Tüm bilgisayar anahtarı açık; altında Tüm tarayıcılar ve uygulamalar yazıyor](../assets/screenshots/open/whole-computer.tr.webp)

Anahtar açıkken uygulama yalnızca sunucu üzerinden çalışan yolları kullanır. Anahtarı kapatırsanız VPN yeniden yalnızca tarayıcıyı ve programların çoğunu kapsar. Sisteme hiçbir şey yüklenmez. Bu yüzden uygulamayı yeniden başlattığınızda tekrar izin vermeniz gerekir.

## Yalnızca bazı siteler

1. **Tüm yöntemler ve ayarlar**, ardından **Bağlantıdan geçecek siteleri seçin** düğmesine basın.
2. Üç seçenekten birini belirleyin:
   - **Hepsi.**
   - **Yalnızca listemdeki siteler.** Diğer siteler VPN olmadan, doğrudan açılır.
   - **Şunlar dışında hepsi.** Bankanız veya VPN'i kabul etmeyen başka siteler için uygundur.
3. Siteleri her satıra bir tane gelecek şekilde yazın.
4. **Kaydet** düğmesine basın.

Doğrudan açılan siteler kendi adresinizi görür.

**Hazır site kuralları** altında kümeleri seçin, hangi sitelerin doğrudan açılacağını kontrol edin ve kaydedin. VPN dışındaki siteler IP adresinizi görür. Yalnızca bunu istiyorsanız onaylayın. Kendi kurallarınız önceliklidir. Yalnızca kendi kurallarınızı tutmak için kümeleri temizleyip kaydedin.

## Yalnızca bazı programlar

Windows ve Linux'ta program listesinin nasıl çalışacağını seçebilirsiniz:

1. **Tüm yöntemler ve ayarlar**, ardından **Bağlantıdan geçecek siteleri seçin** düğmesine basın.
2. **Programlar** altında iki seçenekten birini belirleyin:
   - **Bu programlar VPN kullanmadan.** Diğer her şey VPN kullanırken bu programlar doğrudan bağlanır.
   - **Yalnızca bu programlar VPN üzerinden.** DNS dahil diğer her şey doğrudan bağlanır.
3. **Program seç** düğmesiyle programları ekleyin. Bir program oyun başlatıcısı veya yardımcı bir araç gibi başka bir program başlatıyorsa o dosyayı da ekleyin.
4. **Yalnızca bu programlar VPN üzerinden** seçeneği için **Tüm bilgisayar, tüm programlar (VPN)** ayarını da açıp **Kaydet** düğmesine basın. Sistem proxy'si programları birbirinden ayıramaz.

**Yalnızca bu programlar VPN üzerinden** açıkken hiçbir sunucu yanıt vermiyorsa yalnızca listedeki programların bağlantısı kesilir. **Bağlantı koparsa internete çıkma** seçeneğini işaretli tutun; böylece VPN yeniden başlarken de doğrudan bağlanmazlar. Uygulamanın yerel bağlantı noktasına elle yönlendirilen bir tarayıcı da bu modda VPN kullanır. Liste boşsa bir program ekleyene kadar **Bağlan** düğmesi kapalı kalır.

macOS, hangi programın bağlantı açtığını uygulamaya güvenilir biçimde bildirmediği için bu seçenek orada gizlidir. Bunun yerine yukarıdaki site listelerini kullanın.

Komut satırında `--device` ve bir veya daha fazla `--only-app` yolu verin:

```sh
proxy-workbench unblock up --device --only-app /usr/lib/firefox/firefox
```

## VPN kesilirse

VPN kesildiğinde sitelerin gerçek adresinizi görmemesi için **Tüm yöntemler ve ayarlar → Bağlantıdan geçecek siteleri seçin** yolunu açın, **Bağlantı koparsa internete çıkma** seçeneğini işaretleyip **Kaydet** düğmesine basın. VPN geri gelene kadar tarayıcıdaki siteler bekler. VPN'i dikkate almayan programlar yine doğrudan internete çıkar; onlar için **Tüm bilgisayar** seçeneğini de açın. Uygulamadan çıkmak veya **Bağlantıyı kes** düğmesine basmak bu korumayı sona erdirir.

## İşe yaramadıysa

- **Sistem penceresini kapattınız.** Anahtarı yeniden açıp izin verin.
- **İş veya okul bilgisayarı kullanıyorsunuz.** Sistem izin vermeyebilir. Anahtarı kapalı bırakın; tarayıcı onsuz da çalışır.
- **Başka bir VPN açık.** Önce onu kapatın.
- **Linux anahtarı göstermiyor.** Masaüstü ortamında `pkexec` gerekir. `polkit` paketini (bazı sistemlerde `pkexec`) yükleyip uygulamayı yeniden başlatın.
- **Bir site açılmıyor.** Siteyi **Şunlar dışında hepsi** listesine ekleyin.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
