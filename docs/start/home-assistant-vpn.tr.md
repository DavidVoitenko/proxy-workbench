---
layout: guide
lang: tr
title: "Home Assistant ile VPN proxy"
description: "Yerel bir Home Assistant uygulaması oluşturun ve HTTP ya da SOCKS5 proxy ayarlı bir cihazı kendi VLESS sunucunuza bağlayın."
entrance: open
order: 34.2
---

# Home Assistant ile VPN proxy

[English](home-assistant-vpn.md)

Bunu 64 bit Intel, AMD veya ARM bir bilgisayarda Supervisor ile çalışan Home Assistant OS üzerinde kullanın. Cihazın veya uygulamanın proxy, kullanıcı adı ve parola alanlarının olması gerekir. Yalnızca bu proxy'ye gönderilen istekler onu kullanır. Diğer uygulamalar, DNS ve UDP doğrudan gitmeye devam edebilir. TV'nizde yalnızca ağ geçidi ve DNS alanları varsa [kablolu Linux ağ geçidini](home-gateway.tr.md) kullanın.

Bu yerel uygulama, ağ geçidiyle aynı kapsayıcı imajını kullanır. Supervisor ona dahili bir ağ verir. Home Assistant'ın rotalarına ve DNS ayarlarına dokunmaz. [İzleme paneli](../automation/home-assistant.md) ayrı bir uygulamadır.

## Yerel olarak kurun

1. Proxy Workbench kurulu bir bilgisayarda, yazma izniniz olan bir klasörde şu komutu çalıştırın. Yeni bir klasör adı seçin.

   ```sh
   python -m proxy_workbench.vpn.home_assistant pw_home
   ```

2. `.dockerignore` ve `translations` dahil tüm klasörü Home Assistant üzerindeki `/local_apps/pw_home` (eski adıyla `/addons/pw_home`) konumuna kopyalayın (örneğin yerel Samba paylaşımıyla). Anahtarları bu klasörün dışında tutun.
3. **Ayarlar → Uygulamalar → Uygulama mağazası** (eski adıyla **Eklentiler**) bölümünü açın. Menüden güncellemeleri denetleyin, yerel uygulamalar altında **Proxy Workbench Home** öğesini bulun ve **Yükle** seçeneğini seçin. Derleme için sürümünüze ait yayımlanmış imaj gerekir. [Supervisor yönergelerine](https://developers.home-assistant.io/docs/apps/tutorial/) bakın.
4. **Yapılandırma** bölümünü açın. `server` alanına TLS veya Reality içeren tek bir kişisel VLESS bağlantısı yapıştırın. `password` alanına boşluksuz, yazdırılabilir 12 ila 255 ASCII karakterden oluşan yeni ve rastgele bir parola yazın. Ayarlara ve yedeklere erişimi koruyun; ikisi de her iki gizli bilgiyi içerir.
5. Yalnızca güvenilir bir ev ağında, boşsa `7890/tcp` için ana bilgisayar bağlantı noktasını `7890` yapın. `enabled` ayarını açık (`true`) yapın, kaydedin ve **Başlat** düğmesine basın. Uygulama elle başlar. Her başlatmada VPN bileşenini yeni bir geçici klasöre indirir.

## Tek bir uygulamayı bağlayın ve denetleyin

İstemcide HTTP proxy veya SOCKS5 seçin. Home Assistant'ın yerel adresini, seçtiğiniz bağlantı noktasını, kullanıcı adı olarak `workbench` ve yeni parolanızı girin. SOCKS5'te varsa uzak DNS'i seçin. Parola yerel ağda şifreleme olmadan geçer. Bağlantı noktasını internete kapalı tutun. İstemcide doğrudan bağlantıya otomatik geçişi kapatın.

O uygulamada [adresi denetleyin](check-connection.tr.md). Home Assistant uygulamasını durdurun ve yeni bir sayfa açın. Açılıyorsa istemcinizin doğrudan bağlantıya geçip geçmediğini denetleyin.

## Geri alma

İstemcinin önceki proxy ayarlarını geri yükleyin. Uygulamayı durdurun, `enabled` ayarını kapatın, ana bilgisayar bağlantı noktasını temizleyin ve kaydedin. Artık ihtiyacınız yoksa gizli bilgileri silin veya uygulamayı kaldırın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
