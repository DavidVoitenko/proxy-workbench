---
layout: guide
lang: tr
title: "Mac'te Safari'yi Proxy Workbench üzerinden kullanma"
description: "Tarayıcı uzantısı olmadan macOS sistem proxy ayarlarıyla Safari'yi Proxy Workbench üzerinden yönlendirin."
entrance: open
order: 41
---

# Mac'te Safari'yi Proxy Workbench üzerinden kullanma

[English](safari-mac.md)

Mac'te Safari kullanıyorsunuz ve tarayıcı uzantımız Safari yerine Chrome ve Firefox'ta çalıştığı için Safari'nin Proxy Workbench üzerinden geçmesini istiyorsunuz.

Uygulamaya mı ihtiyacınız var? [Mac'inize kurun](mac.md).

1. Mac'inizde Proxy Workbench'i açın, soldan **İnternet** bölümünü seçin ve **Bağlan** düğmesine basın.
2. **Bağlandınız** veya **Açık, sunucusuz** yazısını bekleyin. Varsayılan **Tarayıcı ve programların çoğu** modunda Proxy Workbench, etkin ağ hizmetinizde macOS HTTP ve HTTPS proxy ayarlarını yapar ve Safari bunları kendiliğinden kullanır ([Apple proxy ayarları](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
3. macOS ağ proxy ayarlarını değiştirmek için yönetici parolanızı isterse sistem penceresinde onaylayın.
4. Safari'yi açın ve sitelerin hangi adresi gördüğünü denetleyin ([Hızı ve adresi kontrol edin](check-connection.tr.md)). Uygulamada **Açık, sunucusuz** yazarken siteler hâlâ kendi adresinizi görür.
5. İşiniz bittiğinde uygulamada veya saat yanındaki Mac menü çubuğunda **Bağlantıyı kes** düğmesine basın. Proxy Workbench önceki macOS proxy ayarlarını geri yükler.

Yabancıların ücretsiz sunucuları üzerinden parola girmeyin veya bankacılık işlemi yapmayın ([Ne kadar güvenli?](is-it-safe.tr.md)).

## İşe yaramadıysa

- **Safari proxy'yi yok sayıyor veya eski ülkenizi gösteriyor.** **Sistem Ayarları → Apple Hesabı → iCloud → Özel Geçiş** bölümünde [iCloud Özel Geçiş](https://support.apple.com/en-us/102602) ayarını kontrol edin ve Proxy Workbench kullanırken duraklatın ya da [**Tüm bilgisayar**](whole-computer.tr.md) seçeneğini açın.
- **macOS'un ne uyguladığını kontrol etmek istiyorsunuz.** Safari'de **Safari → Ayarlar → İleri Düzey → Proxy'ler → Ayarları Değiştir** yolunu açın ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
- **Başka bir VPN zaten açık.** Bağlantısını kesin veya [Göz atarken başka bir VPN'i açık tutun](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) yönergesini izleyin.
- **Bir çökmeden sonra internet yok.** Ayarları geri yüklemesi için Proxy Workbench'i yeniden açın ya da [VPN'den sonra interneti düzeltme](fix-internet.tr.md) sayfasına bakın.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
