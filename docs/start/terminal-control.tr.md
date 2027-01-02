---
layout: guide
lang: tr
title: "Proxy Workbench'i terminalden yönetme"
description: "Uygulama penceresini açmadan bağlanın, durumu ve siteleri kontrol edin, bağlantıyı kesin."
entrance: expert
order: 35
---

# Proxy Workbench'i terminalden yönetme

[English](terminal-control.md)

Pencereyi açmadan bir terminalden bağlanmak, bir sitenin açılıp açılmadığını kontrol etmek ve bağlantıyı kesmek ya da zaten çalışan bir bağlantıyı yönetmek istiyorsunuz.

Python paketiyle komut `proxy-workbench` şeklindedir. Windows yükleyicisiyle `proxy-workbench-cli` olur.

1. Eksikse bağlantı bileşenini bir kez yükleyin: `proxy-workbench unblock install`. İndirme engellenirse kaydedilmiş bir Mihomo arşivini veya `.pwopen` dosyasını `--file FILE` ile verin.
2. İsteğe bağlı: kendi anahtarınızı veya proxy'nizi `proxy-workbench unblock add` (satırı yapıştırıp Ctrl+D tuşlarına basın) veya `proxy-workbench unblock add --file FILE` ile kaydedin. Otomatik mod için bu adımı atlayın.
3. Bağlanın ve bu terminali açık tutun:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   Herkese açık sunuculara soru sormadan izin vermek için `--agree` ekleyin veya yalnızca kendi anahtarlarınız için `--own` kullanın. Yalnızca yerel bir `127.0.0.1:PORT` proxy (HTTP ve SOCKS5) kullanmak için `--system-proxy` seçeneğini çıkarın. Bağlantının beş dakika sonra kendiliğinden kesilmesi için `--try-minutes 5` ekleyin.
4. İkinci bir terminalde durumu ve siteleri kontrol edin:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   Site adı olmadan `check`, yapay zekâ hizmetlerini sınar.
5. İlk terminalde `Ctrl+C` tuşlarına basarak bağlantıyı kesin ya da başka bir terminalden `proxy-workbench unblock down` komutunu çalıştırın.
6. Betikler için `up`, `status`, `check` veya `down` komutlarına `--json` ekleyin.

## İşe yaramadıysa

- **Bileşen eksik (`core_missing`).** Önce `proxy-workbench unblock install` çalıştırın veya `up` komutuna `--archive FILE` ekleyin.
- **Kayıtlı anahtar yok.** `proxy-workbench unblock add` çalıştırın veya `up` komutuna `--auto --agree` verin.
- **Başka bir terminal bağlantıyı görmüyor.** İki komuta da aynı `--data FOLDER` değerini verin.
- **Bir çökmeden sonra ağ ayarları değişmiş halde kaldı.** `proxy-workbench unblock recover` komutunu çalıştırın.
- **Daha fazla seçenek.** [Everything about the connection](../vpn/connection-control.md) ve [A Linux server without a screen](../vpn/linux-server.md) sayfalarına bakın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
