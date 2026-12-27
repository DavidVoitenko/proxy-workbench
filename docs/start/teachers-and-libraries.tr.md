---
layout: guide
lang: tr
title: "Öğretmenler ve kütüphaneciler için not"
description: "Proxy Workbench'i paylaşılan bir bilgisayarda yönetici hakları olmadan kurun ve ziyaretçilere güvenli kullanımı anlatın."
entrance: open
order: 4.9
---

# Öğretmenler ve kütüphaneciler için not

[English](teachers-and-libraries.md)

Bir okul veya kütüphanedeki paylaşılan bilgisayarlara bakıyorsunuz ve uygulamayı yönetici hakları olmadan düzenli biçimde kurup insanlara güvenli kullanımı anlatmak istiyorsunuz.

1. Önce yerel kuralları kontrol edin. Okul veya kütüphane politikanıza bakın ([Proxy Workbench’i iş yerinde kullanabilir miyim?](use-at-work.tr.md), [Kayıt, reklam veya kimlik olmadan VPN](no-account-no-ads.tr.md)), ancak yönetilen makinelerde ağ ayarlarını değiştirmeden önce BT yöneticinize sorun.
2. Yönetici hakları olmayan taşınabilir sürümü kullanın. Windows taşınabilir ZIP paketini yazılabilir bir kullanıcı klasörüne çıkarın veya Linux AppImage'i çalıştırın; ikisi de sistem hizmeti kurmaz ([Portable mode](../program/portable.md)). Önce SHA-256 özetini doğrulayın ([Download warnings](../program/download-warnings.md)).
3. Her ziyaretçiye ayrı bir konuk oturumu verin. Paylaşılan bir makineye asla parola veya kişisel sunucu bağlantısı kaydetmeyin. Kullanım sonrasında **Bağlantıyı kes** düğmesine basın, uygulamadan çıkın ve konuk oturumunu sonlandırın. [Temizleme komutu](../privacy.md) ayarları, kişisel kayıtları, yedekleri ve tarayıcı verilerini korur.
4. Üç basit kuralı paylaşın. Ücretsiz sunucular yabancılara aittir; bu yüzden onları yalnızca açık okuma için kullanın, asla parola, e-posta veya bankacılık için kullanmayın ([Ne kadar güvenli?](is-it-safe.tr.md)). [Sertifika hatası](certificate-error.tr.md) gösteren herhangi bir sayfayı kapatın. İşiniz bittiğinde **Bağlantıyı kes** düğmesine basın ([Herhangi bir VPN nasıl kapatılır veya kaldırılır](turn-off-vpn.tr.md)).
5. Ziyaretçilerin kendi cihazlarında güvenle başlamasına yardımcı olun. Ağ isteği yapmayan yerleşik tarayıcı demosunu gösterin veya doğrulanmış dosyaları çevrim dışı aktarın ([Uygulamayı internet olmadan paylaşın](without-internet.tr.md)).

## İşe yaramadıysa

Bir dosya kaybolursa klasör yazma izinlerini ve antivirüs karantinasını kontrol edin ([Download warnings](../program/download-warnings.md)). Ağ yalnızca birkaç siteye izin veriyorsa bkz. [Yalnızca izin verilen siteler açılıyor](allowed-sites-only.tr.md).

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
