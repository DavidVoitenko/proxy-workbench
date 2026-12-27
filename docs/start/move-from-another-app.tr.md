---
layout: guide
lang: tr
title: "Başka bir VPN uygulamasından geçiş"
description: "Uyumlu sunucu bağlantılarını, abonelikleri ve site istisnalarını Proxy Workbench'e aktarın."
entrance: both
order: 4.5
---

# Başka bir VPN uygulamasından geçiş

[English](move-from-another-app.md)

Başka bir VPN veya proxy uygulamasından Proxy Workbench'e geçiyorsunuz ve bağlantınızı bozmadan sunucularınızı ve site listelerinizi yanınızda taşımak istiyorsunuz.

**Aktarılabilenler:** bağlantılar (`vless://`, `vmess://`, Outline dahil `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`, AmneziaVPN kaynaklı `vpn://`), `https://` abonelikleri, Clash/Mihomo YAML, sing-box JSON, Xray/V2Ray JSON, SIP008 JSON, WireGuard/AmneziaWG `.conf`, Base64 listeleri ve `.pwopen`.

**Aktarılamayanlar:** OpenVPN (`.ovpn`), IKEv2, SoftEther ve yalnızca e-posta ile parolayla giriş yapılan kapalı ücretli VPN uygulamaları. Bir sağlayıcı hesap panelinde WireGuard `.conf` dosyası veriyorsa onun yerine bu dosyayı içe aktarabilirsiniz.

1. Eski uygulamanızda (Hiddify, v2rayN, Nekobox, Clash, Outline, WireGuard veya AmneziaVPN gibi) sunucu bağlantılarını ya da abonelik URL'sini kopyalayın veya yapılandırma dosyasını dışa aktarın. Anahtarları gizli tutun.
2. İki uygulamanın çakışmaması için eski VPN uygulamasının bağlantısını kesip kapatın ([Herhangi bir VPN nasıl kapatılır veya kaldırılır](turn-off-vpn.tr.md)).
3. Proxy Workbench'i açın, **İnternet** bölümüne gidin ve **Kendi proxy’m var** düğmesine basın.
4. Bağlantılarınızı veya `https://` aboneliğinizi yapıştırın ya da bir `.conf`, YAML veya JSON dosyası yüklemek için **Başka neler uygun? → Dosyayı açın** seçeneğine basın. Android'de **Daha fazla → Kendi sunucum veya proxy** bölümünü açın, ardından yapıştırın, **QR kodu tara** veya **Dosya aç** seçeneğini kullanın.
5. **Denetleyin ve bağlanın** düğmesine basın. Doğrudan açılan site istisnalarınız varsa (bankanız gibi) bunları **Tüm yöntemler ve ayarlar → Bağlantıdan geçecek siteleri seçin → Şunlar dışında hepsi** altında ekleyin ([VPN üzerinden neyin geçeceğini seçin](whole-computer.tr.md)).

## İşe yaramadıysa

- **Uygulama dosyayı tanımıyor.** `.ovpn`, IKEv2 ve SoftEther yapılandırmaları motorumuz tarafından desteklenmez. Sağlayıcınızın VLESS, Shadowsocks veya WireGuard dışa aktarımı verip vermediğini kontrol edin.
- **Hiçbir sunucu yanıt vermiyor.** Eski VPN'in tamamen kapalı olduğundan ve anahtarınızın süresinin dolmadığından emin olun ([Kendi sunucunuzu bağlayın](i-have-a-key.tr.md)).
- **Proxy Workbench'in kendisini başka bir bilgisayara taşıyorsunuz.** Bunun yerine [Yeni bilgisayara taşıma](new-computer.tr.md) rehberini kullanın.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
