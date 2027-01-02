---
layout: guide
lang: tr
title: "Discord: ses ve ekran paylaşımı"
description: "UDP ile VPN üzerinden Discord ses hatalarını giderin ve yalnızca Discord’u VPN’den geçirin."
entrance: open
order: 33
---

# Discord: ses ve ekran paylaşımı

[English](discord.md)

Discord sohbeti açılmıyor, ses RTC Connecting veya No Route yazısında takılıyor ya da ekran paylaşımı çalışmıyor.

[Discord Ses Bağlantısı Hataları](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) sayfasında Discord sesinin UDP gerektirdiği ve yalnızca UDP destekleyen VPN’lerde çalıştığı belirtilir. Yalnızca tarayıcıya yönelik bir proxy Discord’un ses trafiğini taşımaz.

## VPN üzerinden yalnızca Discord (Windows ve Linux)

1. Proxy Workbench’i açıp **İnternet** bölümünü seçin. **Tüm yöntemler ve ayarlar** düğmesine, ardından **Bağlantıdan geçecek siteleri seçin** seçeneğine basın.
2. Yalnızca diğer programların gerçek adresinizi kullanması uygunsa devam edin. **Programlar** altında **Yalnızca bu programlar VPN üzerinden** seçeneğini seçin, **Program seç** düğmesine basın ve Discord’u seçin (güncellemeler onu bir sürüm klasörüne koyuyorsa içindeki Discord yürütülebilir dosyasını seçin).
3. Uygulamanın program bazında yönlendirme yapabilmesi ve UDP taşıyabilmesi için **Tüm bilgisayar, tüm programlar (VPN)** ayarını açın.
4. Önce **Kaydet**, sonra **Bağlan** düğmesine basın ([VPN üzerinden nelerin geçeceğini seçin](whole-computer.tr.md)).

Mac’inizde program seçici yoksa sesli aramalar için **Tüm bilgisayar** seçeneğini açın veya web sohbeti için **Yalnızca listemdeki siteler** seçeneğini kullanın.

## Android telefonda

1. [Workbench VPN](phone-android.tr.md) uygulamasını açın, **Ne için: her şey** seçeneğine dokunun ve **Aramalar** seçin (veya **Daha fazla** → **Oyunlar ve aramalar** bölümünü açın).
2. **Bağlan** seçeneğine dokunun. Diğer uygulamaların doğrudan bağlanmasını ve adresinizi sitelere göstermesini kabul ediyorsanız **Daha fazla → VPN kullanan uygulamalar → Yalnızca seçilenler** bölümünü açın ve yalnızca Discord’u seçili bırakın.
3. Geri dönün ve istenirse **Yeniden bağlan** seçeneğine dokunun. Android VPN olmadan bağlantıları engelliyorsa diğer uygulamaların internet erişimi olmaz.

Bazı ücretsiz sunucular UDP’yi engeller. Uzun aramalar ve ekran paylaşımı için [kendi sunucunuzu](own-server.tr.md) kullanmayı düşünebilirsiniz. Ücretsiz herkese açık sunucularda Discord parolanızı girmeyin ([Ne kadar güvenli?](is-it-safe.tr.md)).

## İşe yaramadıysa

- Ses RTC Connecting veya No Route yazısında kalıyor. **Tüm bilgisayar** ayarının açık olduğundan emin olun, ardından UDP geçiren bir sunucu bulmak için **Başka sunucu** düğmesine basın.
- Güncellemeden sonra Discord çalışmayı durdurdu. Bir güncelleme program dosyasını taşımış olabilir. Eski satırı kaldırın ve yeni Discord dosyasını yeniden seçin.
- Ses yalnızca tarayıcıda çalışıyor. [Discord Desteği](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors)’nin önerdiği gibi Discord için yerel güvenlik duvarı veya antivirüs kurallarını kontrol edin.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
