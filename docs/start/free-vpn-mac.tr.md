---
layout: guide
lang: tr
title: "Mac için kayıtsız ücretsiz VPN"
description: "Proxy Workbench'i macOS'te (Apple Silicon ve Intel) hesap ve reklam olmadan Safari ve tüm Mac moduyla kullanın."
entrance: open
order: 62
---

# Mac için kayıtsız ücretsiz VPN

[English](free-vpn-mac.md)

Proxy Workbench, macOS (Apple Silicon ve Intel) için hesap, reklam ve kayıt istemeyen ücretsiz, açık kaynaklı bir VPN’dir. Varsayılan olarak macOS sistem proxy’sini ayarlar; böylece Safari ve diğer tarayıcılar hemen çalışır ve bağlantıyı kestiğinizde ayarlarınız geri yüklenir.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.tr.html">Proxy Workbench’i indir</a></p>

## Mac’te nasıl bağlanılır

1. [İndirme sayfasından](https://proxyworkbench.com/download.tr.html) Mac’iniz için `.dmg` dosyasını indirin (veya Terminal üzerinden yükleyin: `curl -fsSL https://proxyworkbench.com/install.sh | sh`) ve önce SHA-256 sağlama toplamını kontrol edin.
2. Disk görüntüsünü açın ve Proxy Workbench’i **Uygulamalar** klasörüne sürükleyin.
3. Uygulamayı başlatın. macOS uygulamayı doğrulayamadığını söylerse **Bitti** düğmesine tıklayın, **Sistem Ayarları → Gizlilik ve Güvenlik → Güvenlik** bölümünü açın ve **Yine de aç** düğmesine tıklayın ([ayrıntılar](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Soldan **İnternet** bölümünü seçin ve **Bağlan** düğmesine basın. Sistem, proxy ayarlarını değiştirmek için isterse macOS yönetici parolanızı girerek onaylayın.
5. **Bağlandınız** veya **Açık, sunucusuz** yazmasını bekleyin. Uygulamadan veya saat yanındaki menü çubuğu simgesinden bağlantıyı kesin.

Ücretsiz sunucular yabancılar tarafından işletilir: bunlar üzerinden çevrimiçi bankacılık açmayın, parola girmeyin veya iş belgeleriyle çalışmayın ([Ne kadar güvenli?](is-it-safe.tr.md)). Sistem proxy’sini yok sayan programlar için [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini açın.

## macOS neden uygulamayı doğrulayamadığını söylüyor?

Mac derlemesinin henüz ücretli bir Apple Developer imzası yoktur; bu yüzden Gatekeeper gerçek dosyalar için bile uyarır. Bu mesaj zararlı yazılım bulunduğu anlamına gelmez. **Yine de aç** seçeneğini kullanmadan önce indirme sayfasındaki SHA-256 sağlama toplamını doğrulayın.

## Safari ile çalışıyor mu?

Evet. Varsayılan **Tarayıcı ve programların çoğu** modunda Proxy Workbench, macOS HTTP ve HTTPS proxy ayarlarını günceller; böylece Safari herhangi bir tarayıcı uzantısı olmadan bağlantıyı kullanır ([Mac’te Safari kılavuzu](safari-mac.tr.md)).

## Mac’te tek tek uygulamaların VPN’den geçmesini seçebilir miyim?

Hayır. macOS, hangi programın bağlantı açtığını uygulamaya güvenilir biçimde bildirmez; bu nedenle uygulama bazlı liste Mac’te gizlidir. Bunun yerine **Bağlantıdan geçecek siteleri seçin** altında **Şunlar dışında hepsi** veya **Yalnızca listemdeki siteler** seçeneğini kullanın ([ayrıntılar](whole-computer.tr.md#yalnızca-bazı-siteler)).

## İşe yaramadıysa

- **Safari hâlâ eski ülkenizi gösteriyor.** macOS ayarlarında iCloud Özel Geçiş’i duraklatın veya [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini açın ([Safari kılavuzu](safari-mac.tr.md)).
- **Yine de aç düğmesi görünmüyor.** macOS’un denemeyi kaydetmesi için önce uygulamayı bir kez başlatın; düğme yaklaşık bir saat görünür.
- **Bitti düğmesi yok.** macOS 14 veya daha eski bir sürüm kullanıyorsunuz. **Vazgeç** düğmesine tıklayın, **Uygulamalar** klasöründe Control tuşunu basılı tutarak uygulamaya tıklayın, **Aç** seçeneğini ve ardından yeniden **Aç** düğmesini seçin.
- **Başka bir VPN etkin.** Önce diğer VPN’in bağlantısını kesin veya [Bağlandı ama hiçbir şey açılmıyor](connected-but-nothing-opens.tr.md) sayfasına bakın.
- **Çökmeden sonra internet yok.** Proxy ayarlarını geri yüklemek için Proxy Workbench’i yeniden açın veya [VPN sonrası interneti düzelt](fix-internet.tr.md) adımlarını izleyin.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
