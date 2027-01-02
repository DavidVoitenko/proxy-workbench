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

1. Önce güvenilir sunucuları hazırlayın. Lisansı ve iş yeri kurallarını kontrol edin ([Proxy Workbench’i iş yerinde kullanabilir miyim?](use-at-work.tr.md)). İş verileri için asla yabancıların ücretsiz sunucularını kullanmayın; [kendi sunucunuzu](own-server.tr.md) veya ekibe ait ücretli proxy’leri kullanın.
2. Ayrı bir Linux sunucusunda paylaşılan tek bir IPv4 adresiyle on kişiye kadar erişim vermek için adım adım ekip komutunu çalıştırın ([A Linux server without a screen](../vpn/linux-server.md#team-server-for-up-to-ten-people)). Komut, `--confirm` ekleyene kadar paylaşımı kapalı tutar, kişi başı en fazla üç cihazı destekler, günlük trafik sınırlarını, hızı ve bitiş süresini gösterir ve sisteme dokunmadan sınırları güncellemeyi (`limits`) veya bir `systemd` birimi (`service`) yazdırmayı sağlar.
3. Bunun yerine masaüstünüzden paylaşmak için **İnternet → Tüm yöntemler ve ayarlar → Deneyimli kullanıcılar için → İnternetinizi paylaşın** bölümünü açın, konuk sayısını (en fazla 20), kişi başı günlük trafiği ve gün sayısını (1 ile 365 arası) ayarlayın, açık bağlantı noktalarını önizleyin ve her kişiye kendi davetini gönderin ([Başkalarına erişim verin](../vpn/access-for-others.md)). Konukların açtığı siteler sizin IP adresinizi görür. Cihaz başına özel abonelikler için (en fazla 32 etkin izin, 60 sn ile 90 gün arası) [Device grants](../vpn/vpn-grants.md) bölümünü kullanın. Havuzlara veya koleksiyonlara salt okunur API v1 erişimi için [Team access](../gateway/team-access.md) bölümünü kullanın.
4. Ayrılan bir ekip arkadaşının tüm erişimini tek işlemle iptal edin. Her ekip arkadaşının izin kimliklerini ve konuk API anahtarı kimliklerini bir kez `team bind <member> <id>` komutuyla bağlayın. Biri ayrıldığında `team leave <member>` ile önizleyin ve `team leave <member> --confirm` ile onaylayın: bu komut sunucudaki tüm cihazlarını iptal eder, eski özel davet dosyalarını siler, bağlı cihaz izinlerini ve konuk API anahtarlarını iptal eder ve ayrı `closed` ile `failed` listeleri yazdırır. Masaüstü paylaşımında o kişinin satırındaki **Kapat** düğmesine basın (Hysteria 2 konuklarının yeniden bağlanması gerekebilir).
5. Gerektiğinde HTTP API için iş hesabıyla oturum açmayı (OIDC) kullanın. [examples/team-oidc/](../../examples/team-oidc/compose.oidc.yml) (`oauth2-proxy` + `Caddy`) içindeki hazır örneği kopyalayın: API container’ı dışarıya açılmış bağlantı noktası olmadan yalnızca iç bir Docker ağında kalır ve bir iş hesabını devre dışı bırakmak, sonraki `OIDC_COOKIE_REFRESH` kontrolünde (varsayılan olarak 15 dakika) erişimi kapatır. Bu örnek yalnızca HTTP/API erişimini sınırlar; VPN tünelleri için kişiyi `team leave` ile iptal edin veya cihazları kendi Headscale/Tailscale ağınız üzerinden yönetin ([Use a personal Tailscale exit node](../gateway/tailnet-exit.md)).
6. Paylaşılan statik anahtarları yenileyin. Bir aboneliği iptal etmek sonraki indirmeleri durdurur ancak eski bir cihazda kayıtlı statik sunucu anahtarını silemez. O anahtarı sunucunuzda değiştirin.
7. Ajans müşteri hesaplarını ayırın (müşterinin izniyle). Her müşterinin özel proxy’sini **Proxy’lerim** bölümünde saklayın ya da **Rotasyonlu Gateway → Grup bağlantı noktaları** içinde müşteri başına bir yerel TCP bağlantı noktası oluşturun ([Group ports](../gateway/group-ports.md)).
8. Her müşteri bağlantı noktasını kendi tarayıcı profiline bağlayın. Bağlantı noktalarını tarayıcı uzantısı için dışa aktarın ([Browser groups](../gateway/browser-groups.md)) ya da **Antidetect tarayıcıya** seçeneğiyle ayrı profillere gönderin ([Antidetect browsers](../gateway/antidetect.md)).

## İşe yaramadıysa

İnternet sağlayıcınız gelen paylaşımı engelliyorsa [kendi sunucunuzu](own-server.tr.md) kullanmayı düşünün. Uygulama yeniden başlatıldığında grup bağlantı noktaları kapalı başlar; gerektiğinde onları tekrar başlatın. Eski bir ekip arkadaşı hâlâ bağlanıyorsa cihazına ayrı bir statik anahtar kopyalanmadığından emin olun.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
