---
layout: guide
lang: tr
title: "Küçük ofis, ayrılan çalışanlar ve müşteri profilleri"
description: "On kişiye kadar erişim paylaşın, biri ayrıldığında erişimi kapatın ve ajans müşteri hesaplarını ayrı tutun."
entrance: expert
order: 34
---

# Küçük ofis, ayrılan çalışanlar ve müşteri profilleri

[English](small-team.md)

Küçük bir ekip veya ajans yönetiyorsunuz ve on kişiye kadar davet göndermeniz, biri ayrıldığında erişimi kesmeniz ve müşteri hesaplarını ayrı tutmanız gerekiyor.

1. Önce güvenilir sunucuları hazırlayın. Lisansı ve iş yeri kurallarını kontrol edin ([Proxy Workbench’i iş yerinde kullanabilir miyim?](use-at-work.tr.md)). İş verileri için asla yabancıların ücretsiz sunucularını kullanmayın; [kendi sunucunuzu](own-server.tr.md) veya ekibe ait ücretli proxy'leri kullanın.
2. Sınırlar ve süreyle on kişiye kadar davet edin. **İnternet → Tüm yöntemler ve ayarlar → Deneyimli kullanıcılar için → İnternetinizi paylaşın** bölümünde konuk sayısını (en fazla 20), kişi başı günlük trafiği ve gün sayısını (1 ile 365 arası) ayarlayın, açık bağlantı noktalarını önizleyin ve her kişiye kendi davetini gönderin ([Başkalarına erişim verin](../vpn/access-for-others.md)). Konukların açtığı siteler sizin IP adresinizi görür. Cihaz başına özel abonelikler için (en fazla 32 etkin izin, 60 sn ile 90 gün arası) [Device grants](../vpn/vpn-grants.md) bölümünü kullanın. Havuzlara veya koleksiyonlara salt okunur API v1 erişimi için [Team access](../gateway/team-access.md) bölümünü kullanın.
3. Biri ayrıldığında erişimi iptal edin. **İnternetinizi paylaşın** bölümünde o kişinin satırındaki **Kapat** düğmesine basın; böylece diğer herkes çalışmaya devam eder (Hysteria 2 konuklarının yeniden bağlanması gerekebilir). Cihaz abonelikleri için **Kaynaklar → Cihaz erişimini yönet** bölümünü açıp **Erişimi iptal et** seçeneğini seçin (veya `vpn-grants revoke` komutunu çalıştırın). API anahtarları için `team-access revoke --key-id <ID>` komutunu çalıştırın.
4. Paylaşılan statik anahtarları yenileyin. Bir aboneliği iptal etmek gelecekteki indirmeleri durdurur ancak eski bir cihazda kayıtlı statik sunucu anahtarını silemez. O anahtarı sunucunuzda değiştirin.
5. Ajans müşteri hesaplarını ayırın (müşterinin izniyle). Her müşterinin özel proxy'sini **Proxy’lerim** bölümünde saklayın ya da **Rotasyonlu Gateway → Grup bağlantı noktaları** içinde müşteri başına bir yerel TCP bağlantı noktası oluşturun ([Group ports](../gateway/group-ports.md)).
6. Her müşteri bağlantı noktasını kendi tarayıcı profiline bağlayın. Bağlantı noktalarını tarayıcı uzantısı için dışa aktarın ([Browser groups](../gateway/browser-groups.md)) ya da **Antidetect tarayıcıya** seçeneğiyle ayrı profillere gönderin ([Antidetect browsers](../gateway/antidetect.md)).

## İşe yaramadıysa

İnternet sağlayıcınız gelen paylaşımı engelliyorsa [kendi sunucunuzu](own-server.tr.md) değerlendirin. Uygulama yeniden başlatıldığında grup bağlantı noktaları kapalı başlar; gerektiğinde yeniden başlatın. Eski bir ekip arkadaşı hâlâ bağlanıyorsa cihazına ayrı bir statik anahtar kopyalanmadığından emin olun.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
