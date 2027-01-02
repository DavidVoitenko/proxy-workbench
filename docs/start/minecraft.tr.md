---
layout: guide
lang: tr
title: "Minecraft sunucusu VPN veya proxy'yi reddediyor"
description: "Bilgisayarda veya Android'de diğer uygulamalar VPN'de kalırken Minecraft'ın doğrudan bağlanmasına izin verin."
entrance: open
order: 23
---

# Minecraft sunucusu VPN veya proxy'yi reddediyor

[English](minecraft.md)

VPN veya proxy açıkken bir Minecraft çok oyunculu sunucusu bağlantınızı reddediyor.

Birçok çok oyunculu sunucu, botları ve yasak aşmayı önlemek için bilinen VPN ve proxy adreslerini engeller. [Minecraft Yardım](https://help.minecraft.net/hc/en-us) sayfası da çok oyunculu bağlantı başarısız olduğunda VPN, proxy, güvenlik duvarı, NAT ve bağlantı noktalarını denetlemeyi önerir. Yalnızca IP adresinizi oyun sunucusuna göstermeyi kabul ediyorsanız istisna ekleyin. Aynı Java dosyasını kullanan diğer programlar da VPN dışından çıkabilir.

## Bilgisayarda

1. Proxy Workbench'i açın ve soldan **İnternet** bölümünü seçin. Uygulama henüz yok mu? [İndirin](https://proxyworkbench.com/download.tr.html) ve [güvenle açın](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **Tüm yöntemler ve ayarlar**, ardından **Bağlantıdan geçecek siteleri seçin** seçeneğine basın.
3. Windows veya Linux'ta **VPN kullanmayan programlar** altında **Program seç** düğmesine basın ve hem Minecraft Launcher'ı hem de başlattığı oyun veya Java dosyasını ekleyin ([VPN üzerinden tek program](one-program.tr.md) rehberine bakın).
4. Mac'inizde program seçici yoksa **Şunlar dışında hepsi** seçeneğini seçin ve sunucunun alan adını girin. Bu, alt alan adlarını da kapsar.
5. **Kaydet** düğmesine basın, Minecraft'ı yeniden başlatın ve sunucuya tekrar katılın.

## Android telefonda

1. [Workbench VPN](phone-android.tr.md) uygulamasını açın ve **Daha fazla**, ardından **VPN kullanan uygulamalar** seçeneğine dokunun.
2. **Seçilenler hariç tümü** seçeneğini seçin ve Minecraft'ı kapatın. Oyun sunucusu adresinizi görecektir. Android VPN olmadan bağlantıları engelliyorsa oyunun internet erişimi olmaz.
3. Geri dönün, istenirse **Yeniden bağlan** seçeneğine dokunun ve Minecraft'ı yeniden başlatın.

Bilgisayarda **Adresimi her zaman gizle** açıkken istisna listesi duraklar. Her sunucunun VPN ve proxy kurallarına her zaman uyun.

## İşe yaramadıysa

- Sunucu sizi hâlâ reddediyor. Başlatıcının kullandığı Java dosyasını eklediğinizden emin olun.
- Minecraft'ın kendisi ağınızda engellenmiş. Oyunu hariç tutmak yerine VPN'i açık tutun, **Tüm bilgisayar** seçeneğini açın ve **Başka sunucu** veya [kendi proxy'nizi](own-proxy.tr.md) deneyin.
- Diğer çok oyunculu hatalar. Oyun sürümünüzün sunucuyla eşleştiğinden emin olun ve [Minecraft Yardım](https://help.minecraft.net/hc/en-us) sayfasındaki hesap veya güvenlik duvarı ipuçlarını denetleyin.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
