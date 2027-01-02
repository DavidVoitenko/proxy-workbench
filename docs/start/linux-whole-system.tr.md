---
layout: guide
lang: tr
title: "Tüm Linux sistemini tek bir adresten geçirin"
description: "Deneme ve denetimle tüm Linux sistemini tek bir proxy veya sunucu adresinden yönlendirin."
entrance: expert
order: 36
---

# Tüm Linux sistemini tek bir adresten geçirin

[English](linux-whole-system.md)

Tarayıcı proxy ayarları terminal araçlarını, arka plan hizmetlerini ve pek çok Linux uygulamasını doğrudan bağlantıda bırakır. Hazır bir komut ve denetimle tüm Linux makinesini tek bir adresten yönlendirebilirsiniz.

Masaüstünde uygulamayı normal kullanıcınızla çalıştırın. **İnternet → Tüm yöntemler ve ayarlar** bölümünden [Tüm bilgisayar](whole-computer.tr.md) seçeneğini seçin. Sistem, polkit aracılığıyla yalnızca ağı yapılandıran bölüm için izin ister.

Aşağıdaki komutlar, `proxy-workbench` paketinin sistem genelinde kurulu olduğu bir sunucu içindir. AppImage dosyasını root olarak çalıştırmayın. Tam koruma (`--device --kill-switch`) için Linux çekirdeği 5.12 veya daha yenisi, nftables desteği (`nf_tables`) ve `ip` komutu gerekir. iptables kurallarını elle değiştirmeniz gerekmez. Otomatik başlatma için `systemd` gerekir. Her kullanıcı ayrı anahtarlar tutar; bu yüzden tüm adımlarda aynı hesabı kullanın.

1. Mihomo bileşenini root için kurun: `sudo proxy-workbench unblock install`.
2. Adresinizi kaydedin (`socks5://user:pass@host:port`, `http://...` gibi bir proxy veya `vless://...`, `wireguard://...` gibi bir sunucu bağlantısı): `sudo proxy-workbench unblock add` yazın, satırı yapıştırın ve Ctrl+D tuşlarına basın. Şema içermeyen düz bir `host:port` proxy için `--kind socks5` veya `--kind http` ekleyin.
3. Erişimi kaybederseniz her şeyin kendiliğinden geri dönmesi için önce beş dakikalık denemeyle başlayın:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   SSH üzerinden bağlıysanız uygulama SSH bağlantı noktasını bulur ve ulaşılabilir tutar. Bağlantı noktasını bulamazsa `--open-port 22` ekleyin. Denetimden sonra `--try-minutes 5` bölümünü kaldırın (veya herkese açık sunucular için `--own` yerine `--auto --agree` yazın).
4. İkinci bir terminalde durumu ve görünen çıkış adresini denetleyin:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. Bağlantıyı `Ctrl+C` veya `sudo proxy-workbench unblock down` ile kesin. Linux ile otomatik başlatmak için:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

## İşe yaramadıysa

- **Başka bir VPN (WireGuard, Tailscale) etkin.** `--device`, o tünelin bozulmaması için işlemi reddeder; önce onu kapatın veya doğrudan SSH üzerinden giriş yapın.
- **Root anahtar olmadığını söylüyor.** `add` komutunu `sudo` olmadan çalıştırmak anahtarları normal kullanıcınıza kaydetmiştir; `sudo proxy-workbench unblock add` komutunu çalıştırın.
- **Gelen bir hizmet bağlantı noktasının açık kalması gerekiyor.** `--open-port PORT` ekleyin (ana makinedeki TCP; Docker kapsayıcıları kill switch tarafından kapalı tutulur).
- **Daha fazla ayrıntı.** [Ekransız Linux sunucusu](../vpn/linux-server.md) sayfasına bakın.

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
