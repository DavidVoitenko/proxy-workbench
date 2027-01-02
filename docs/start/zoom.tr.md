---
layout: guide
lang: tr
title: "Zoom ve görüntülü toplantılar"
description: "Donan veya bağlanmayan Zoom aramalarını düzeltin ve görüntülü toplantılar için uygun bir sunucu seçin."
entrance: open
order: 32
---

# Zoom ve görüntülü toplantılar

[English](zoom.md)

Zoom toplantıları donuyor, ses kesiliyor ya da ağınızda bağlantı kurulamıyor.

## Ne yapmalı

1. [Zoom'un ağ rehberi](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548), gecikmeye yol açtıkları için gerçek zamanlı ses ve görüntüde web proxy'lerini atlamayı önerir. Zoom'un IP adresinizi görmesini kabul ediyorsanız [VPN üzerinden tek program](one-program.tr.md) yöntemiyle Zoom'u hariç tutabilirsiniz.
2. Ağınız Zoom'u engelliyorsa Proxy Workbench'i açın, **İnternet** bölümünü seçin, **Bağlan** düğmesine basın ve Zoom'un UDP medya akışlarının ([Zoom Support](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548) belgesine göre 3478, 3479 ve 8801 ile 8810 arası bağlantı noktaları) VPN üzerinden geçmesi için **Tüm bilgisayar** seçeneğini açın ([VPN'den nelerin geçeceğini seçin](whole-computer.tr.md)).
3. **Ülke** altından yakın bir ülke seçin ([Ülke seçin](choose-country.tr.md)).
4. Toplantıdan önce hızı ve kararlılığı kontrol etmek için **Hız ve adres temizliği** düğmesine basın ([Hızı ve adresi kontrol edin](check-connection.tr.md)).
5. Mikrofonunuzu ve kameranızı kontrol etmek için kısa bir deneme aramasına katılın.

## Android telefonda

1. [Workbench VPN](phone-android.tr.md) uygulamasını açın, **Ne için: her şey** seçeneğine dokunun ve **Aramalar**'ı seçin.
2. **Bağlan** düğmesine dokunun. Ses gecikiyorsa **Daha fazla** → **Oyunlar ve aramalar** altından UDP gecikmesini kontrol edin.

Ücretsiz herkese açık sunucular arama sırasında yavaşlayabilir veya bağlantısı kesilebilir. İş aramaları veya uzun toplantılar için [kendi sunucunuz](own-server.tr.md) daha kararlıdır.

## İşe yaramadıysa

- Ses veya görüntü kesik kesik geliyor. Daha yakın bir ülke seçin veya **Başka sunucu** düğmesine basın ve arama sırasında HD videoyu kapatın.
- Zoom ağ hatası gösteriyor. **Tüm bilgisayar** seçeneğinin açık olduğundan emin olun. İş veya okul ağlarında katı güvenlik duvarları UDP'yi tamamen engelleyebilir.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
