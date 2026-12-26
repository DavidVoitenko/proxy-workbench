---
layout: guide
lang: tr
title: "WhatsApp mesajları ve aramaları"
description: "UDP ile VPN üzerinden WhatsApp aramalarını düzeltin veya mesajlar için resmi WhatsApp Chat Proxy'sini çalıştırın."
entrance: open
order: 30
---

# WhatsApp mesajları ve aramaları

[English](whatsapp.md)

WhatsApp mesajları gitmiyor ya da sesli ve görüntülü aramalar yeniden bağlanıyor yazısında kalıp düşüyor.

## Android telefonda aramalar ve mesajlar

1. [Workbench VPN](phone-android.tr.md) uygulamasını açın, **Ne için: her şey** seçeneğine dokunun ve uygulamanın UDP'yi düşük ve dengeli gecikmeyle geçiren sunucuları seçmesi için **Aramalar** öğesini seçin.
2. **Bağlan** düğmesine dokunun ve **Sunucusuz** yerine bir sunucu üzerinden bağlandığından emin olun.
3. Aramalar hâlâ takılıyorsa UDP yanıt sürelerini karşılaştırmak için **Daha fazla** → **Oyunlar ve aramalar** bölümünü açıp **Oyun sunucusu bul** seçeneğine dokunun.

## Bilgisayarda aramalar ve mesajlar

1. Proxy Workbench'i açın, **İnternet** bölümünü seçin, **Bağlan** düğmesine basın ve **Tüm bilgisayar** seçeneğini açın ([VPN'den nelerin geçeceğini seçin](whole-computer.tr.md)).
2. WhatsApp aramaları UDP ve TCP 3478, 3480 ve 3484 bağlantı noktalarına ihtiyaç duyar ([WhatsApp calling FAQ](https://faq.whatsapp.com/1318057905455179)). Yalnızca tarayıcı proxy'si aramaları taşımaz.

## Telefon VPN'i olmadan mesajlar için proxy

1. Docker kurulu bir Linux bilgisayarda `proxy-workbench whatsapp-proxy` komutunu kullanın. Planı gözden geçirin (`plan`), imajı doğrulayın, ardından proxy'yi başlatın (`start`) ve kurulum yönergelerini alın (`guide`) ([WhatsApp proxy guide](../gateway/whatsapp-proxy.md)).
2. Güvenilir bir ağ kullanın. Açık bağlantı noktalarına ulaşabilen herkes bu proxy'yi kullanabilir. Telefonunuzda WhatsApp Ayarlar → Depolama ve veriler → Proxy bölümünü açıp adresi girin ([WhatsApp proxy FAQ](https://faq.whatsapp.com/520504143274092)).

WhatsApp'ın yerleşik sohbet proxy'si metin ve medyayı taşır; sesli veya görüntülü aramaları taşımaz. Mesajlar WhatsApp tarafından uçtan uca şifrelenmeye devam eder.

## İşe yaramadıysa

- Aramalar sürekli yeniden bağlanıyor. Bazı ücretsiz sunucular UDP'yi engeller veya düşürür. **Başka sunucu** düğmesine basın ya da daha yakın bir ülke seçin. Düzenli aramalar için [kendi sunucunuz](own-server.tr.md) daha kararlıdır.
- WhatsApp Web çalışıyor, masaüstü uygulaması çalışmıyor. **Tüm bilgisayar** seçeneğinin açık olduğundan emin olun.
- Docker proxy'sini durdurduktan sonra mesajlar duruyor. WhatsApp'taki proxy ayarını kapatın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
