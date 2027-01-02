---
layout: guide
lang: tr
title: "Herhangi bir VPN nasıl kapatılır veya kaldırılır"
description: "iPhone, Android, Windows veya Mac’te bir VPN’i kapatın ya da silin; internet kesilirse geri getirin."
entrance: both
order: 6
---

# Herhangi bir VPN nasıl kapatılır veya kaldırılır

[English](turn-off-vpn.md)

VPN’i kapatmak onu cihazda bırakır. Kaldırmak ise siler. Ücretli abonelik her iki durumda da sürer: [nasıl iptal edileceğine bakın](cancel-vpn-subscription.tr.md). Cihaz iş yerinize veya okulunuza mı ait? Önce cihazla ilgilenen kişilere sorun.

## iPhone ve iPad

1. **Ayarlar → Genel → VPN ve Aygıt Yönetimi** bölümünü açın.
2. VPN’i kapatmak için oradan bağlantısını kesin.
3. Kaldırmak için yanındaki “i” simgesine, ardından **VPN’i Sil** seçeneğine dokunun ve onaylayın ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)).
4. VPN uygulamasını da silin: simgesine basılı tutun, **Uygulamayı Sil** seçeneğini seçin ve silin ([Apple](https://support.apple.com/en-us/101550)).

## iPhone’daki VPN kendi kendine açılıyor

- **İstek Üzerine Bağlan.** VPN’in yanındaki “i” simgesine dokunun. **İstek Üzerine Bağlan** seçeneğini görüyorsanız kapatın.
- **Uygulama.** Bir VPN uygulaması VPN’i yeniden ekleyebilir. Uygulama içinden otomatik bağlantıyı kapatın veya uygulamayı silin.
- **Profil.** **Ayarlar → Genel → VPN ve Aygıt Yönetimi** bölümünde istemediğiniz profile, ardından **Profili Sil** seçeneğine dokunun ve iPhone’u yeniden başlatın. Profille birlikte gelen ayarlar ve uygulamalar da silinir ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).

## Android

1. **Ayarlar → Ağ ve internet → VPN** bölümünü açın. Menü adları telefondan telefona değişir: bulamazsanız ayarlarda “VPN” araması yapın.
2. VPN’in yanındaki dişli simgesine dokunun. VPN’i kapatın. **Her zaman açık VPN** açık mı? Onu da kapatın.
3. Kaldırmak için **Unut** seçeneğine dokunun ([Google](https://support.google.com/android/answer/9089766)).
4. Bir uygulamayla mı geldi? **Google Play**’de profil resminize dokunun, **Uygulamaları ve cihazı yönetin** → **Yönet** bölümünü açın, uygulamayı seçip **Kaldır** düğmesine basın ([Google](https://support.google.com/googleplay/answer/13627402)).

## Windows

1. Kapatmak için görev çubuğundaki ağ simgesini seçin ve VPN’i kapatın. Aynı VPN’ler **Ayarlar → Ağ ve internet → VPN** bölümünde de görünür ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)).
2. Kendi programı olan bir VPN için: **Ayarlar → Uygulamalar → Yüklü uygulamalar** bölümünü açın, programı bulun, üç noktaya ve **Kaldır** seçeneğine basın ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)).
3. Windows’a elle eklenmiş bir bağlantı PowerShell ile kaldırılabilir: `Get-VpnConnection` adları gösterir, `Remove-VpnConnection -Name "the name"` ise seçilen bağlantıyı siler ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)).

## Mac

1. **Sistem Ayarları**’nı açın ve soldan **VPN** bölümüne tıklayın. Anahtarı kapatın.
2. Kaldırmak için yanındaki “i” simgesine, ardından **Konfigürasyonu Kaldır** seçeneğine tıklayın ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)). **İstek üzerine bağlan** da aynı sayfada bulunur: VPN geri geliyorsa onu kapatın.
3. Profil için: **Sistem Ayarları → Genel → Aygıt Yönetimi** bölümünde profili seçip kaldırın ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).
4. Uygulama için: varsa kendi kaldırıcısını çalıştırın, yoksa **Uygulamalar** klasöründen **Çöp Sepeti**’ne sürükleyin ([Apple](https://support.apple.com/en-us/102610)).

## VPN’den sonra internet yok

Bir VPN geride proxy veya DNS ayarı bırakabilir. Önce bilgisayarı yeniden başlatın, ardından buraya bakın. İş bilgisayarında bu ayarlar bilerek yapılmış olabilir.

- **Windows, proxy.** **Ayarlar → Ağ ve internet → Ara sunucu**: **Ara sunucu kullan** yanındaki **Ayarla** düğmesine basın, kapatın ve **Kaydet**’e basın. Aynı işlemi **Kurulum betiği kullan** için de yapın ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)).
- **Windows, DNS.** **Ayarlar → Ağ ve internet → Wi-Fi** veya **Ethernet** bölümünde ağınızı açın, **IP ataması** yanındaki **Düzenle** düğmesine basın, **Otomatik (DHCP)** seçeneğini seçip **Kaydet**’e basın ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)). Önce eski değerleri bir yere not edin.
- **Mac, proxy.** **Sistem Ayarları → Ağ**, bağlantınız, **Ayrıntılar → Proxy’ler**: kendi kurmadığınız proxy’leri kapatın ve **Tamam**’a basın.
- **Mac, DNS.** Aynı **Ayrıntılar** penceresinde **DNS** bölümüne geçin: sizin eklemediğiniz sunucuyu seçip eksi düğmesine basın ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac)).

## VPN Proxy Workbench idiyse

- **Bağlantıyı kes**, uygulamanın değiştirdiği internet ayarlarını geri verir.
- Program çöktüyse uygulamayı yeniden başlatın. Ayarların geri alınmadığını söylerse **Ayrıntılar**, ardından **Ayarları geri yükle** düğmesine basın.
- Tüm bilgisayar için şifreli DNS’i açtınız mı? **Önceki ayarları geri yükle** düğmesine basın.
- Her şeyi kaldırmak için [Uygulamayı kaldırın](remove-the-app.tr.md) adımlarını izleyin.

Uygulama yalnızca kendi yaptığı değişiklikleri geri alır. Başka bir VPN’in bıraktıklarını yukarıdaki gibi elle kaldırmanız gerekir.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
