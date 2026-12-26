---
layout: guide
lang: az
title: "Bütün ev üçün VPN: konsol, televizor, iPhone"
description: "Yalnız şlüz və DNS dəyişərək PlayStation, Xbox, Switch, Apple TV, televizor və ya telefonu bir Linux Docker konteyneri ilə qoşun."
entrance: open
order: 34
---

# Bütün ev üçün VPN: konsol, televizor, iPhone

[English](home-gateway.md)

## Mənə uyğun gələcəkmi?

**Sizə nə lazımdır:**

- Həmişə açıq qalan və yönləndiriciyə (router) **Ethernet kabeli** ilə qoşulmuş Linux kompüteri (64 bitlik OS ilə Raspberry Pi, mini kompüter və ya `macvlan` ilə Docker işlədən NAS).
- Linux nüvəsi **4.11 və ya daha yeni**, `/dev/net/tun` və `nf_tables` (ilkin qapalı rejim üçün lazımdır). Bir çox köhnə NAS modelində, o cümlədən bir çox Synology modelində yenidən başlatmadan sonra `/dev/net/tun` olmur və ya nüvə 4.4 işləyir, buna görə bu tələblərə cavab vermir. Əvvəlcə Linux kompüterində yoxlayın:

  ```sh
  uname -r; ls /dev/net/tun /proc/sys/net/ipv4/ip_unprivileged_port_start
  ```

  Nüvə versiyası `4.11` və ya daha yüksək olmalı, hər iki yol mövcud olmalıdır.
- Linux kompüterində Wi-Fi bu rejim üçün işləmir (`macvlan` üçün simli kart lazımdır), Windows və Mac-dəki Docker isə konteynerə ev şəbəkənizdə öz ünvanını verə bilmir.

**Nə vaxt başqa yol daha yaxşıdır:**

Həmişə açıq simli Linux kompüteriniz yoxdursa, bu təlimat sizə uyğun gəlməyəcək. Xbox, Apple TV və əksər Samsung və ya LG televizorlarında proxy sahəsi yoxdur, buna görə şlüzlə onların trafiki yönləndiricidə dəyişiklik etmədən VPN-dən keçir. Linux serveri olmadan başqa yollar da var:

- [Xbox](xbox.az.md): Windows mobil giriş nöqtəsi, Windows kompüterindən Ethernet kabeli və ya yönləndirici.
- [PlayStation](playstation.az.md) və [Nintendo Switch](nintendo-switch.az.md): Android telefondan və ya kompüterdən proxy.
- [Android TV və Google TV](android-tv.az.md): Workbench VPN-i birbaşa televizora quraşdırın.
- Samsung, LG və Apple TV: HDMI kabeli, ekranın tam əks etdirilməsi və ya yönləndirici ([Televizor, konsol və ya yönləndirici](tv-console-router.az.md)).

Həmin Linux kompüterində bir konteyner işlədirsiniz və cihazda yalnız **IP**, **Şlüz** və **DNS** dəyişirsiniz. Konsola və ya televizora heç nə quraşdırılmır və yönləndirici olduğu kimi qalır.

> **Açıq məhdudiyyətlər:** pulsuz serverlər tanımadığınız şəxslərə məxsusdur və sahibləri evinizin hansı saytları açdığını görür (ünvan gizlətməyi yandırmasanız, banklar, ödəniş xidmətləri, satıcı hesabları və [siyahımızdakı](../vpn/finance-domain-sources.md) dövlət xidmətləri birbaşa gedir). Pulsuz serverlər mağaza, video və yükləmələr üçün işləyir, dostlarla onlayn oyunlar üçün **yox**: onlayn oyun üçün yavaşdırlar və çox vaxt UDP ötürmürlər. Onlayn oyun və ya gündəlik ev istifadəsi üçün [öz serveriniz](i-have-a-key.az.md) daha yaxşıdır.

### Yalnız DNS dəyişə bilirsinizsə

DNS cihaza saytın ünvanını bildirir. Yolu isə şlüz müəyyən edir. DNS konteynerin ünvanını qaytarsa belə, bağlantının əvvəlindəki sayt adı (SNI) gizli ola bilər. Brauzer paylaşılan serverə bir bağlantı üzərindən bir neçə sayt sorğulaya bilər. Şlüz şifrələnmiş sorğuların içindəki adları oxuya bilmir. Öz DNS-i olan tətbiq birbaşa gedə bilər.

Burada yalnız DNS rejimi yoxdur. DNS-i artıq dəyişmisinizsə, əvvəlki dəyərini bərpa edin. [Öz serverinizlə yönləndirici](home-router.az.md) istifadə edə bilərsiniz. Proxy, istifadəçi və şifrə sahələri olan tətbiqlər üçün [Home Assistant](home-assistant-vpn.az.md) bölməsinə baxın.

### Starlink istifadə edirsinizsə

Yönləndiricidə Ethernet portu və ya uyğun adapter lazımdır. Kompüteri kabellə qoşun. Televizor ona eyni ev şəbəkəsində çata bilməlidir. Təcrid olunmuş qonaq şəbəkəsi televizorun yoxlama səhifəsini açmasına mane ola bilər. Aşağıda göstərildiyi kimi öz şəbəkə ünvanlarınızdan istifadə edin. Yönləndiricini normal rejimində saxlayın. Bypass yandırmağa və ya internetə port açmağa ehtiyac yoxdur.

## Quraşdırma

1. [compose.gateway.yml](../../compose.gateway.yml) faylını simli Linux kompüterinizdə (Raspberry Pi, mini kompüter və ya uyğun NAS) bir qovluğa endirin.
2. Yanında simli şəbəkə kartınız, ev alt şəbəkəniz, yönləndirici ünvanınız və konteyner üçün boş ünvanla `.env` faylı yaradın (dəyərləri tək dırnaq içində yazın):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Bu kompüterdəki `ip route` əmri həmin rəqəmləri göstərir. `default via 192.168.1.1 dev eth0` sətrində yönləndirici `via` sözündən sonra, kart isə `dev` sözündən sonra gəlir. `PW_NET_CARD` Wi-Fi deyil, yönləndiriciyə kabellə qoşulmuş simli Ethernet interfeysi olmalıdır. Konteyner üçün heç kimin istifadə etmədiyi bir ünvan götürün, alt şəbəkənin sonuna yaxın olması daha yaxşıdır.

   Açarınız və ya abunəliyiniz var? Onu `PW_VPN_KEY='...'` daxilinə yazın və `PW_VPN_STRANGERS` sətrini silin.
3. Konteyneri işə salın: `docker compose -f compose.gateway.yml up -d`.
4. `docker compose -f compose.gateway.yml ps` əmri `healthy` göstərənədək gözləyin.
5. Hər cihaz üçün dəqiq rəqəmləri və addımları, həmçinin istifadə edilən serverin ölkəsini və gecikməsini çap edin:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

6. PlayStation, Xbox, Switch, Apple TV, televizor (Android TV, Google TV, Samsung və ya LG), iPhone, Android və ya Windows cihazınızda şəbəkə ayarlarını açın, IP və DNS üçün **Manual** (Əllə) və ya **Static** (Statik) seçin və yuxarıdakı əmrin göstərdiyi dörd dəyərin hamısını daxil edin: cihazın IP ünvanı, alt şəbəkə maskası (və ya prefiks uzunluğu), şlüz (yönləndirici) və DNS. iPhone-da əvvəlcə **Configure IP** bölməsində **Save** (Yadda saxla) düyməsinə toxunun, sonra **Configure DNS** bölməsini açın, köhnə qeydləri silin, DNS ünvanını əlavə edin və **Save** düyməsinə toxunun.

## Televizor üçün addımlar

Menyu adları modeldən və ildən asılı olaraq bir qədər fərqlənir. `steps` əmrinin göstərdiyi dörd rəqəmi daxil edin (cihazın IP-si, alt şəbəkə maskası və ya prefiks uzunluğu, şlüz və DNS). Həm **Şlüz**, həm də **DNS** sahəsinə konteynerin ünvanı yazılır.

- **Android TV / Google TV:** televizor APK fayllarını quraşdırmağa icazə verirsə, [Workbench VPN-i birbaşa televizora quraşdırmaq](android-tv.az.md) daha sadədir və Linux kompüteri lazım olmur. Əvəzinə ev şlüzündən istifadə etmək üçün **Ayarlar → Şəbəkə və İnternet → Wi-Fi və ya Ethernet şəbəkəniz → IP ayarları → Statik** bölməsini açın. Cihazın IP-sini, şlüzünü, prefiks uzunluğunu (məsələn `24`) və DNS 1-i daxil edin.
- **Samsung (Tizen):** **Settings → General (və ya Connection) → Network → Network Status → IP Settings** bölməsini açın. **IP setting** seçimini **Enter manually** edin (və ayrıca göstərilirsə **DNS setting** seçimini də **Enter manually** edin), sonra IP Address, Subnet Mask, Gateway və DNS Server sahələrini doldurun.
- **LG (webOS):** **Settings (dişli çarx işarəsi) → All Settings → General → Network** bölməsini açın (köhnə webOS-də: **All Settings → Network**). **Wired Connection (Ethernet)** və ya **Wi-Fi Connection → Other Wi-Fi Settings → Advanced Wi-Fi Settings → Edit** seçin. **Set Automatically** seçimini söndürün, IP Address, Subnet Mask, Gateway və DNS Server sahələrini doldurun, sonra **Connect** seçin.
- **Roku:** şlüz burada istifadə edilə bilmir. [Roku şəbəkə quraşdırması](https://support.roku.com/en-us/article/connect-to-wifi) yalnız simli və ya Wi-Fi, şəbəkə və şifrə soruşur, şlüz və ya DNS üçün sahələr yoxdur. Öz serverinizlə yönləndirici və ya [Windows giriş nöqtəsi](tv-samsung-lg.az.md#through-a-windows-computer) istifadə edin.

## Konsolum həqiqətən VPN-dən keçir?

**Brauzeri olan cihazda** (televizor, telefon, kompüter) `http://` və konteynerin ünvanını, məsələn `http://192.168.1.250` açın. Bir neçə saniyədən sonra səhifə bunlardan birini deyir:

- *Bu cihaz VPN-dən keçir*, ölkə və gecikmə ilə.
- *Bu cihaz VPN-dən keçmir*, və nə daxil etməli olduğu.
- *Hazırda heç bir server işləmir*, və cihazın bağlı olduğu və ya birbaşa getdiyi.

Səhifə yalnız göstərir. Orada basılacaq heç nə yoxdur və yalnız konteynerdən istifadə edə bilən cihazlar üçün açılır.

Yaşıl “VPN işləyir” işarəsi brauzer şlüzün daxili səhifəsinə həm ünvanla, həm də adla çatdıqda və şlüz VPN-ə qoşulduqda görünür. Bu, brauzer ayarlarını yoxlayır. Hər tətbiqi və ya IPv6-nı yoxlaya bilmir. Nəticəni paylaşmaq üçün ekran görüntüsünü yalnız işarə və üç addım olan qutuya qədər kəsin. Cihaz ünvanı kənarda qalır.

**Brauzeri olmayan konsol üçün** son on dəqiqədə hər cihazın hansı yolla getdiyini konteynerdən soruşun:

```sh
docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container devices
```

```text
Now: the VPN works, delay 48 ms.

Devices of the last 10 minutes:

  Device         Through the VPN   Directly    Refused
  192.168.1.50   5 s ago           -           -
  192.168.1.70   -                 1 min ago   -   (always directly)
  192.168.1.99   -                 -           2 min ago
```

Konsolun ünvanı onun şəbəkə ayarlarındadır. Orada mağazanı açın və yenidən baxın: **Through the VPN** (VPN ilə) altındakı vaxt yeni olmalıdır. **Refused** (Rədd edildi) şifrələməsiz bağlantı da ola bilər: pulsuz serverlərlə konteyner onu dayandırır, çünki server sahibi onu oxuya bilər. Siyahı konteynerin yaddaşında on dəqiqə qalır və saytları saxlamır.

## Fərqli cihazlar üçün fərqli qaydalar

Bütün ayarlar `.env` faylına yazılır. Cihaz ünvanı ilə göstərilir, bir neçəsi vergüllə ayrılır. Buna görə belə cihaza **sabit ünvan** verin: cihazda əllə daxil edin və ya yönləndiricidə təhkim edin. Dəyişiklikdən sonra `docker compose -f compose.gateway.yml up -d` icra edin.

### VPN dayandıqda televizor işləməyə davam edir

```sh
PW_VPN_DIRECT_WHEN_DOWN='192.168.1.70'
```

Server işləyərkən televizor hamı kimi VPN-dən keçir. Heç biri işləmədikdə birbaşa internetə çıxır, digər bütün cihazlar isə bağlı qalır. Keçid təxminən bir dəqiqə çəkir və server qayıdan kimi televizor yenidən onunla gedir. Birbaşa gedərkən saytlar əsl ünvanınızı görür və sizdə bloklananlar açılmır.

`PW_VPN_DEVICES` siyahısında da olan cihaz bağlı qalır: həmin siyahı "yalnız VPN ilə" deməkdir. Konteynerin özü söndürüldükdə ondan istifadə edən heç bir cihazda internet olmur.

### Uşaq rejimi

```sh
PW_VPN_KIDS='192.168.1.60, 192.168.1.61'
```

Bu cihazlar üçün konteyner böyüklər üçün saytları rədd edir: ictimai [Steven Black siyahısından](https://github.com/StevenBlack/hosts) təxminən 48 000 ad və onların altındakı hər şey. Siyahını VPN ilə yükləyir və həftədə bir dəfə yeniləyir. Yeniləmə alınmazsa, köhnə siyahı qüvvədə qalır. İlk işə düşmədə olduğu kimi heç bir siyahı yoxdursa, o gələnədək bu cihazlar **internetsiz** qalır.

**Bu köməkdir, zəmanət deyil.** O, yalnız siyahıdakı adları tanıyır, buna görə yeni sayt, eləcə də axtarış sistemindəki, mesajlaşma tətbiqlərindəki və sosial şəbəkələrdəki şəkillər keçə bilər. Uşaq bundan mobil internet, cihazdakı başqa VPN və ya proxy, şəbəkə ayarlarındakı başqa ünvan və ya şlüz, yönləndiricidə hələ də açıq olan IPv6 və ya sayt adlarını gizlədən brauzerlə yan keçə bilər. Konteyner ayrıca bir cihaz üçün DNS xidmətinin ailə süzgəcini də yandıra bilmir, çünki hamı üçün bir DNS-i var. Telefonun, konsolun və ya televizorun valideyn nəzarətini də qurun.

### Daha az reklam

```sh
PW_VPN_BLOCK_ADS='yes'
```

Kompüterdəki proqramda **Block ads and trackers** (Reklamları və izləyiciləri blokla) açarı ilə eyni siyahıdan istifadə edərək konteyner bütün cihazlar üçün reklam və izləyici adlarını rədd edir. Bu, reklam bloklayıcısı quraşdırıla bilməyən televizorlarda kömək edir. YouTube-da olduğu kimi video ilə eyni ünvandan gələn reklamlar qalır. Bir tətbiq işləməyi dayandırarsa, sətri silin.

### Oyunlar

```sh
PW_VPN_UDP='yes'
```

Oyunlara və səsə UDP lazımdır və bir çox pulsuz server onu ötürmür. Bu ayarla konteyner qoşulduqdan sonra səkkizədək işləyən serveri sınayır və UDP ötürən ən aşağı gecikməli serveri saxlayır. Bu təxminən yarım dəqiqə çəkir və bu müddətdə yükləmələr kəsilə bilər. Kimsə oynayarkən serveri dəyişmir. `devices` və `steps` gecikməni göstərir.

## IPv6-nı yoxlayın

Konteyner yalnız IPv4 ilə işləyir. Yönləndiriciniz IPv6 paylayırsa, cihazlar yönləndiricinin IPv6 ünvanını və IPv6 DNS-ini saxlayır, buna görə trafiklərinin bir hissəsi heç bir VPN serveri işləmədikdə belə VPN-dən yan keçərək birbaşa yönləndiricidən gedir.

- **Necə görmək olar:** cihazın şəbəkə təfərrüatları IPv6 ünvanı və ya IPv6 DNS (iki nöqtə `:` olan uzun ünvanlar) göstərir, IP yoxlama saytı VPN ölkəsi əvəzinə adi ünvanınızı və ya ölkənizi göstərir, ya da heç bir VPN serveri cavab vermədikdə saytlar hələ də açılır.
- **Necə düzəltmək olar:** əvvəlcə yönləndirici ayarlarında IPv6-nı söndürün (əksər televizor, konsol və telefonlarda öz IPv6 açarı yoxdur). Windows-da şəbəkə adapteri xüsusiyyətlərində **Internet Protocol Version 6 (TCP/IPv6)** seçimini də söndürə bilərsiniz.

## Server dayandıqda və əvvəlki hala necə qayıtmalı

Cihazlar ondan istifadə etdiyi müddətdə konteyner işləməyə davam etməlidir. İlkin qapalı rejimdə konteynerin işə düşdüyü ilk andan (açılma zamanı qısa bir-iki saniyə istisna olmaqla) blok aktivdir: heç bir VPN serveri cavab vermədikdə bu cihazlardan gələn **IPv4** trafiki birbaşa çıxmaq əvəzinə dayanır. Yönləndiricidə və ya cihazda IPv6 söndürüldükdə heç nə birbaşa çıxmır.

Cihazı normal internetə qaytarmaq üçün onun IP və DNS ayarlarını yenidən **Automatic** (Avtomatik) edin (LG-də: **Set Automatically** seçimini yenidən yandırın).

Yalnız televizor davam etməlidir, yoxsa hamı? Baxın: [VPN dayandıqda televizor işləməyə davam edir](#vpn-dayandıqda-televizor-işləməyə-davam-edir). `PW_VPN_WHEN_DOWN='direct'` bütün cihazların birbaşa getməsinə icazə verir.

Bütün ayarlar və daxili iş prinsipi: [Docker quraşdırması](../automation/docker.md#home-gateway).

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-da layihəyə yazın.
