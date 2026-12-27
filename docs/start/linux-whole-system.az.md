---
layout: guide
lang: az
title: "Bütün Linux-u bir ünvandan göndərin"
description: "Sınaq və yoxlama ilə bütün Linux sistemini bir proksi və ya server ünvanından yönləndirin."
entrance: expert
order: 36
---

# Bütün Linux-u bir ünvandan göndərin

[English](linux-whole-system.md)

Brauzer proksi ayarları terminal alətlərini, arxa plan xidmətlərini və bir çox Linux tətbiqini birbaşa bağlantıda saxlayır. Bütün Linux maşınını hazır əmr və yoxlama ilə bir ünvandan yönləndirə bilərsiniz.

Tam qoruma (`--device --kill-switch`) root kimi işləyir və Linux nüvəsi 5.12 və ya daha yeni versiyanı (avtomatik başlamaq üçün ayrıca `systemd`) tələb edir. Hər istifadəçi ayrıca açar saxlayır, buna görə hər addımda `sudo` istifadə edin.

1. Root üçün Mihomo komponentini quraşdırın: `sudo proxy-workbench unblock install`.
2. Ünvanınızı saxlayın (`socks5://user:pass@host:port`, `http://...` kimi proksi və ya `vless://...`, `wireguard://...` kimi server keçidi): `sudo proxy-workbench unblock add`, sətri yapışdırın və Ctrl+D basın. Sxemsiz sadə `host:port` proksisi üçün `--kind socks5` və ya `--kind http` əlavə edin.
3. Əlaqə itərsə hər şeyin özü geri qayıtması üçün əvvəlcə beş dəqiqəlik sınaqla başlayın:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   SSH ilə daxil olduqda tətbiq SSH portunu tapır və əlçatan saxlayır. Portu tapa bilməsə, `--open-port 22` əlavə edin. Yoxladıqdan sonra `--try-minutes 5` hissəsini silin (və ya ictimai serverlər üçün `--own` əvəzinə `--auto --agree` yazın).
4. İkinci terminalda vəziyyəti və görünən çıxış ünvanını yoxlayın:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. `Ctrl+C` və ya `sudo proxy-workbench unblock down` ilə bağlantını kəsin. Linux ilə avtomatik başlatmaq üçün:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

Pəncərəli Linux masaüstündə əvəzində **Internet → All ways and settings → Entire computer** (İnternet → Bütün üsullar və ayarlar → Bütün kompüter) seçimini yandırın (`polkit`/`pkexec` lazımdır; bax: [VPN-dən nəyin keçəcəyini seçin](whole-computer.az.md)).

## Alınmadısa

- **Başqa VPN (WireGuard, Tailscale) aktivdir.** `--device` həmin tuneli pozmamaq üçün imtina edir; əvvəlcə onu söndürün və ya birbaşa SSH ilə daxil olun.
- **Root açarların olmadığını deyir.** `sudo` olmadan `add` işlətmək açarları adi istifadəçiyə saxlayıb; `sudo proxy-workbench unblock add` əmrini işə salın.
- **Gələn xidmət portu açıq qalmalıdır.** `--open-port PORT` əlavə edin (host-un özündə TCP; Docker konteynerləri kill switch ilə bloklanmış qalır).
- **Ətraflı məlumat.** Bax: [Ekransız Linux serveri](../vpn/linux-server.md).

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə yazın.
