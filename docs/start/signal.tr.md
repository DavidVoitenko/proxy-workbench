---
layout: guide
lang: tr
title: "Signal mesajları, aramaları ve TLS proxy"
description: "Signal'ı VPN üzerinden bağlayın, bir proxy bağlantısı açın veya Linux'ta kendi Signal TLS proxy'nizi başlatın."
entrance: open
order: 31
---

# Signal mesajları, aramaları ve TLS proxy

[English](signal.md)

Signal ağınızda mesaj göndermiyor ya da sesli ve görüntülü aramaları bağlayamıyor.

## Ne yapmalı

1. Cihazınızda varsa önce Signal'ın yerleşik sansür aşma özelliğini deneyin (Signal Settings → Privacy → Advanced → Censorship circumvention).
2. Bilgisayarda Proxy Workbench'i açın, **İnternet** bölümünü seçin, **Bağlan** düğmesine basın ve Signal Desktop ile UDP arama trafiğinin VPN üzerinden geçmesi için **Tüm bilgisayar** seçeneğini açın ([VPN'den nelerin geçeceğini seçin](whole-computer.tr.md)).
3. Telefonda güvendiğiniz birinin gönderdiği Signal proxy bağlantısını (`https://signal.tube/#...`) açın ve Signal'da onaylayın ([Signal Proxy Support](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Kendi Signal proxy'nizi çalıştırın

1. Linux'ta Docker, sunucuya yönlendirilmiş bir alan adı ve `/etc/letsencrypt/live/` içinde o ada ait mevcut bir sertifika gerekir. TCP 443 bağlantı noktasının boş olduğu bir adres kullanın. Bu bağlantı noktasına ulaşabilen herkes proxy'yi Signal için kullanabilir.
2. Her iki örneği sunucunuzun IPv4 adresi ve alan adıyla değiştirin. Bunu sunucu terminalinde çalıştırın.

   ```sh
   proxy-workbench chat-proxy signal --host 192.168.40.3 --domain relay.example.org --confirm
   ```

3. Planı gözden geçirin ve başlatmak için `yes` yazın. `--confirm` olmadan yalnızca planı görürsünüz. QR kodunu tarayın veya ekranda yazan bağlantıyı telefonunuzda açın. Signal'da onaylayın. Bağlantıyı gizli olarak paylaşın.
4. Bitirmek için Signal'da proxy'yi kapatın ve ekranda yazan komutu `--stop` ile çalıştırın. Sertifika yenileme için [sunucu rehberine](../gateway/whatsapp-proxy.md), kendi kurulum adımları için ise [resmi Signal projesine](https://github.com/signalapp/Signal-TLS-Proxy) bakın.

## Android telefonda

1. [Workbench VPN](phone-android.tr.md) uygulamasını açın, **Ne için: her şey** seçeneğine dokunun ve **Aramalar** öğesini seçin.
2. **Bağlan** düğmesine dokunun. Ses kalitesi dengesizse **Daha fazla** → **Oyunlar ve aramalar** bölümünü kontrol edin.

Signal mesajları ve aramaları uçtan uca şifreler; bu yüzden proxy veya VPN sunucusu mesaj içeriklerini okuyamaz. Ancak proxy IP adresinizi görebilir. Signal aramaları TCP 443 bağlantı noktasına ihtiyaç duyar ve UDP açık olduğunda (grup aramaları için 3478 ve 10000 bağlantı noktaları dâhil) en iyi şekilde çalışır ([Signal Support](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## İşe yaramadıysa

- Mesajlar gidiyor, aramalar çalışmıyor. Sunucu UDP'yi engelliyor olabilir. Bilgisayarda **Başka sunucu** düğmesine basın veya Android'de **Oyunlar ve aramalar** bölümünü kullanın.
- Signal Desktop çevrim dışı kalıyor. **Tüm bilgisayar** seçeneğinin açık olduğunu kontrol edin.
- Bir TLS proxy bağlantısı bağlanmıyor. Proxy'yi çalıştıran kişiye sorun ya da onun yerine VPN'e geçin.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
