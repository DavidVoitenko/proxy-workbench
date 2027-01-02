---
layout: guide
lang: az
title: "Öz VPN serveriniz üçün yönləndirici faylı hazırlayın"
description: "Altı yönləndirici ailəsi üçün WireGuard profili və ya OpenClash üçün VLESS profili yaradın. Faylı oflayn yoxlayın və geri dönüş yolunu saxlayın."
entrance: open
order: 34.1
---

# Öz VPN serveriniz üçün yönləndirici faylı hazırlayın

[English](home-router.md)

Sizə [öz serveriniz](own-server.az.md) və yönləndirici (router) üçün ayrı klient profili lazımdır. Eyni WireGuard klientini eyni vaxtda telefonda təkrar istifadə etməyin. Pulsuz açıq siyahıları yönləndiricidən uzaq saxlayın. Əmr bir yerli fayl götürür və serverin kimə məxsus olduğunu yoxlaya bilmir.

## Faylı hazırlayın

1. **Əvvəlcə kompüterinizdə ehtiyat nüsxə saxlayın.** Hazırkı DNS, marşrut, cihaz qaydaları və VPN ayarlarını qeyd edin. Yoxlama zamanı yönləndiriciyə kabelli bağlantı saxlayın. Yeni profil adı istifadə edin.
2. Proxy Workbench quraşdırılmış Linux və ya macOS-də şəxsi profilinizi məxfi yerli qovluqda `input.conf` kimi yadda saxlayın. Limit 16 KiB-dir. Adi fayl istifadə edin və açarı əmr sətrindən kənarda saxlayın.
3. Aşağıdakı birinci sütundan bir ad seçin. Məsələn, Keenetic üçün icra edin:

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. İdxal etməzdən əvvəl `router-kit/steps.txt` faylını açın. Proqram profili oflayn yoxlayır, idxal faylını `0600` icazələri ilə yazır və yönləndiricini dəyişməz saxlayır. Hər dəfə yeni qovluq seçin. Qovluğu və ehtiyat nüsxəni məxfi saxlayın.

WireGuard bir interfeys, bir peer, bir IPv4 ünvanı və `AllowedIPs = 0.0.0.0/0` olan standart klient faylı tələb edir. IPv6 ünvanı daxil edirsinizsə, onunla birlikdə `::/0` əlavə edin. Yalnız IPv4 olan profil IPv6 trafikinin tuneldən yan keçməsini dayandırmaq üçün `::/0` da göstərə bilər. Skriptlər, axtarış domenləri, AmneziaWG və üst-üstə düşən marşrutlar rədd edilir. Proqram təmiz `home.conf` yazır və onu yenidən təhlil edir. İdxal etməzdən əvvəl modelinizin IPv6, DNS və əlavə sahə dəstəyini yoxlayın.

VLESS [OpenClash](https://github.com/vernesong/OpenClash) və uyğun Mihomo nüvəsi olan `openwrt` üçündür. Giriş faylında TLS sertifikat yoxlaması və ya Reality ilə tək bir VLESS keçidi saxlayın. Əmr `home.yaml` yaradır. OpenClash-də **Config Manage → Upload** istifadə edin. Aktivləşdirməzdən əvvəl marşrutlama və DNS ayarlarını yoxlayın. Bu, OpenWrt üçün ayrıca paketdir. Cədvəldəki heç bir başqa hədəf bu əmrdə VLESS qəbul etmir.

## WireGuard-ı hara idxal etməli

Modeliniz üçün istehsalçının təlimatından istifadə edin. Göstərilən klient və ya idxal seçimi yoxdursa, burada dayanın.

| Ad | İdxal və marşrutlama |
| --- | --- |
| `openwrt` | [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js) ilə [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client). Network → Interfaces bölməsində `pwhome` adlı WireGuard VPN interfeysi əlavə edin. Load configuration istifadə edin. Şəbəkə ekranı zonasını, yönləndirməni və Route Allowed IPs seçimini yoxlayın. İlkin marşrut bütün evə təsir edə bilər. |
| `keenetic` | WireGuard ilə [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html). Other connections → WireGuard bölməsində Import from a file seçin. [Tunel vasitəsilə internetə çıxışı](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) və bağlantı prioritetlərini yoxlayın. |
| `mikrotik` | `wg-import config-file` ilə [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/). `home.conf` faylını Files bölməsinə yükləyin, sonra `steps.txt` faylındakı idxal əmrindən istifadə edin. İdxaldan sonra yüklənmiş faylı silin. İnterfeys ünvanını, marşrutları, şəbəkə ekranını və source NAT-ı yoxlayın. Təkcə idxal televizoru yönləndirmir. |
| `asus-merlin` | WireGuard Client ilə [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog). VPN → VPN Client bölməsində WireGuard seçin, faylı idxal edin və VPN Director-da cihaz qaydasını təyin edin. |
| `gl-inet` | [GL.iNet firmware 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). VPN → WireGuard Client bölməsində profili əllə əlavə edin və faylı yükləyin. VPN Dashboard-da profili və cihazları seçin. |
| `fritzbox` | [WireGuard provayder idxalı olan FRITZ!OS](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). Internet → Permit Access → VPN (WireGuard) bölməsində şəbəkə bağlantısı əlavə edin. Uzaq tərəf üçün mövcud konfiqurasiya seçin və faylı idxal edin. Hansı cihazların ondan istifadə edəcəyini yoxlayın. |

## Yoxlama və geri qaytarma

Aktivləşdirməzdən əvvəl DNS, IPv6 və tunel kəsildikdə trafiki bloklama seçimini yoxlayın. Əks halda yönləndirici trafiki birbaşa göndərə bilər. Mümkündürsə bir cihazla başlayın. [Ünvanını yoxlayın](check-connection.az.md) və VPN serverini ayırdıqda yeni səhifənin yüklənməyi dayandırdığını təsdiqləyin.

Geri qaytarmaq üçün yeni cihaz qaydanızı silin, yeni profili söndürüb silin, sonra əvvəlki marşrutları, şəbəkə ekranını və DNS-i bərpa edin. OpenWrt üçün `ifdown pwhome` yalnız həmin adla yaratdığınız interfeysi dayandırır. OpenClash üçün onu dayandırın və əvvəlki faylı və rejimi bərpa edin. MikroTik-də söndürməzdən əvvəl interfeys adını yoxlayın. Tam ehtiyat nüsxəni bərpa etmək sonrakı dəyişiklikləri də geri qaytarır və yönləndiricini yenidən başladır. Əvvəlcə `steps.txt` faylındakı ayrıca addımları oxuyun.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-da layihəyə yazın.
