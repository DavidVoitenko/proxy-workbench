---
layout: guide
lang: tr
title: "Proxy Workbench’i iş yerinde kullanabilir miyim?"
description: "AGPL-3.0 ve GPL-3.0 kapsamında ticari ve kurum içi kullanıma izin verilir. Lisansın sade anlamı ve BT yöneticinize sormanız gerekenler."
entrance: open
order: 4.8
---

# Proxy Workbench’i iş yerinde kullanabilir miyim?

[English](use-at-work.md)

Evet. Proxy Workbench’in açık kaynak lisansları, ticari ve kurum içi işler dahil bir şirkette ücretsiz kullanıma izin verir. İş bilgisayarına yüklemeden veya şirket ağında çalıştırmadan önce BT yöneticinize sorun. Bu sayfa hukuki tavsiye değildir.

## Sade sözlerle AGPL-3.0 ve GPL-3.0

- **Bilgisayar programı, Python paketi ve konteyner:** [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE).
- **Android uygulaması:** [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) (Mihomo motoru içine gömülüdür).
- **Kurum içi ve ticari kullanım:** ücretsiz olarak izinlidir. Kopyaları tek bir kuruluş içinde çalıştırmak dağıtım sayılmaz ([GNU GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#InternalDistribution)).
- **Şirket içinde tutulan değişiklikler:** kuruluşunuz dışındaki kimse değiştirilmiş kopyayı almıyorsa veya ağ üzerinden ona erişmiyorsa bunları yayınlamak zorunda değilsiniz.
- **Dışarıya veya ağ üzerinden paylaşılan değişiklikler:** değiştirilmiş bir kopyayı başkalarına verirseniz veya AGPL-3.0 kapsamında dış kullanıcıların değiştirilmiş bir sürümü ağ üzerinden kullanmasına izin verirseniz, değişen kaynak kodunu aynı lisans altında vermeniz gerekir ([AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html)).
- **Garanti yoktur.** Daha fazlası: [Lisanslar](../program/licences.md).

## İş bilgisayarı ve şirket verileri

1. **Önce BT yöneticinize sorun.** Şirket politikaları çoğu zaman uygulama yüklemeyi, proxy/DNS ayarlarını değiştirmeyi veya kurumsal güvenlik duvarını aşmayı kısıtlar.
2. **İş verilerini asla yabancıların sunucuları üzerinden göndermeyin.** Ücretsiz herkese açık sunucular ve proxy’ler, site adlarını ve şifrelenmemiş trafiği gören bilinmeyen kişilere aittir ([Ne kadar güvenli?](is-it-safe.tr.md)). İş görevleri için yalnızca onaylı şirket proxy’lerini veya [kendi sunucunuzu](own-server.tr.md) kullanın.
3. **Güvenlik incelemesi için.** Her hedef ana bilgisayar ve yerel dosya [Teknik gizlilik başvurusunda](../privacy-technical.md) belgelenmiştir. Otomatik güncelleme kontrolleri `PROXY_WORKBENCH_UPDATES=off` ile kapatılabilir.
4. **Lisansları uygulamanın içinde okuyun.** Bilgisayarda **Nasıl çalışır → Lisanslar** bölümünü açın. Android’de **Daha fazla → Yardım → Lisanslar** bölümünü açın.

Yerel kuralları da kontrol edin: [Yaşadığınız yerde VPN yasal mı?](is-vpn-legal.tr.md).

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
