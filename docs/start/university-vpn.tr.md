---
layout: guide
lang: tr
title: "Üniversite VPN'i ve Proxy Workbench birlikte"
description: "Eğitim siteleri için kampüs VPN'inizi açık tutun; Proxy Workbench diğer siteleri tarayıcıda açsın."
entrance: open
order: 38
---

# Üniversite VPN'i ve Proxy Workbench birlikte

[English](university-vpn.md)

Kampüs portalları ve kütüphane dergileri için üniversite VPN'inizin açık kalması, diğer sitelerin ise iki VPN birbirini bozmadan Proxy Workbench üzerinden açılması gerekiyor.

1. Önce üniversitenizin ağ kurallarını kontrol edin ([Proxy Workbench'i işte kullanabilir miyim?](use-at-work.tr.md)). Üniversite VPN'inizi her zamanki gibi bağlayın.
2. Proxy Workbench'i açın ve **İnternet → Tüm yöntemler ve ayarlar → Bağlantıdan geçecek siteleri seçin** bölümüne gidin.
3. **Tarayıcı ve programların çoğu** seçeneğini seçin ve **Tüm bilgisayar** seçeneğini kapalı bırakın. Böylece Proxy Workbench sistem proxy'sini kullanır ve üniversite tüneline dokunmaz.
4. **Şunlar dışında hepsi** seçeneğini seçin, üniversite alan adlarınızı her satıra bir tane gelecek şekilde girin (portal, e-posta, kütüphane) ve **Kaydet** düğmesine basın. Bu siteler doğrudan üniversite VPN'iniz üzerinden gider.
5. **İnternet** bölümüne dönüp **Bağlan** düğmesine basın. **Tüm bilgisayar** seçeneğini deneyip bir çakışma gördüyseniz **Yalnızca tarayıcıyı bağlayın** düğmesine basın. Başka bir VPN hakkında uyarı bandı çıkarsa listenizi gözden geçirmek için **İş sitelerini belirt** düğmesine basın.

Site istisnalarını kullanırken **Adresimi her zaman gizle** seçeneğini kapalı bırakın: açıkken istisnalar yok sayılır.

Üniversite hesaplarını, sınavları veya kurum içi kaynakları asla yabancıların ücretsiz sunucuları üzerinden göndermeyin ([Ne kadar güvenli?](is-it-safe.tr.md)). Windows ve Linux'ta bir masaüstü uygulamasını **VPN kullanmayan programlar** altında da hariç tutabilirsiniz ([VPN üzerinden tek bir program](one-program.tr.md)); macOS'ta yukarıdaki site listesini kullanın.

## İşe yaramadıysa

- **Kampüs portalı yeniden giriş istiyor veya adresi reddediyor.** Tüm üniversite alt alan adlarını **Şunlar dışında hepsi** listesine ekleyin, kaydedin ve sayfayı yenileyin.
- **Üniversite VPN'iniz yerel proxy değişikliklerini engelliyor.** Kampüs BT destek birimine danışın. Yönetilen ağ ilkelerini aşmaya çalışmayın.
- **Hâlâ çakışıyor.** [Keep another VPN on while browsing](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) yönergesini izleyin veya [Bağlandı ama hiçbir şey açılmıyor](connected-but-nothing-opens.tr.md) sayfasını kontrol edin.

Olmadı mı? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
