---
layout: guide
lang: tr
title: "Tüm ev için VPN: konsol, TV, iPhone"
description: "PlayStation, Xbox, Switch, Apple TV, TV veya telefonu yalnızca Ağ Geçidi ve DNS değiştirerek tek bir Linux Docker kapsayıcısı üzerinden bağlayın."
entrance: open
order: 34
---

# Tüm ev için VPN: konsol, TV, iPhone

[English](home-gateway.md)

## Bana uyar mı?

**Gerekenler:**

- Sürekli açık kalan ve yönlendiriciye **Ethernet kablosuyla** bağlı bir Linux bilgisayar (64 bit işletim sistemli Raspberry Pi, mini bilgisayar veya `macvlan` ile Docker çalıştıran bir NAS).
- Linux çekirdeği **4.11 veya daha yeni**, `/dev/net/tun` ve `nf_tables` (varsayılan kapalı mod için gerekir). Birçok Synology modeli dahil eski NAS cihazlarının çoğunda yeniden başlatmadan sonra `/dev/net/tun` eksik olur veya çekirdek 4.4 çalışır; bunlar koşulları karşılamaz. Önce Linux bilgisayarda denetleyin:

  ```sh
  uname -r; ls /dev/net/tun /proc/sys/net/ipv4/ip_unprivileged_port_start
  ```

  Çekirdek sürümü `4.11` veya daha yüksek olmalı ve iki yol da bulunmalıdır.
- Linux bilgisayardaki Wi-Fi bu modda çalışmaz (`macvlan` kablolu kart gerektirir). Windows ve Mac üzerindeki Docker ise kapsayıcıya ev ağınızda kendi adresini veremez.

**Ne zaman başka bir yol daha iyidir:**

Sürekli açık kablolu bir Linux bilgisayarınız yoksa bu rehber size uymaz. Xbox, Apple TV ve çoğu Samsung veya LG TV'de proxy alanı yoktur; ağ geçidiyle bu cihazların trafiği yönlendiricide değişiklik yapmadan VPN üzerinden geçer. Linux sunucusu olmadan şu yolları kullanabilirsiniz:

- [Xbox](xbox.tr.md): Windows mobil etkin noktası, Windows bilgisayardan Ethernet kablosu veya yönlendirici.
- [PlayStation](playstation.tr.md) ve [Nintendo Switch](nintendo-switch.tr.md): Android telefondan veya bilgisayardan proxy.
- [Android TV ve Google TV](android-tv.tr.md): Workbench VPN'i doğrudan TV'ye yükleyin.
- Samsung, LG ve Apple TV: HDMI kablosu, tüm ekran yansıtma veya yönlendirici ([TV, oyun konsolu veya yönlendirici](tv-console-router.tr.md)).

O Linux bilgisayarda tek bir kapsayıcı çalıştırırsınız ve cihazda yalnızca **IP**, **Ağ Geçidi** ve **DNS** değiştirirsiniz. Konsola veya TV'ye hiçbir şey yüklenmez, yönlendirici de olduğu gibi kalır.

> **Dürüst sınırlar:** ücretsiz sunucular yabancılara aittir ve sahipleri evinizin hangi siteleri açtığını görür (bankalar, ödeme servisleri, satıcı hesapları ve devlet servisleri [listemizden](../vpn/finance-domain-sources.md) adres gizleme açılmadıkça doğrudan gider). Ücretsiz sunucular mağaza, video ve indirmeler için işe yarar, arkadaşlarla çevrimiçi oyunlar için **uygun değildir**: çevrimiçi oyunlarda yavaştır ve çoğu zaman UDP geçirmez. Çevrimiçi oyun veya günlük ev kullanımı için [kendi sunucunuz](i-have-a-key.tr.md) daha iyidir.

### Yalnızca DNS değiştirebiliyorsanız

DNS cihaza bir sitenin adresini söyler. Rotayı ise ağ geçidi belirler. DNS kapsayıcının adresini döndürse bile bağlantı başındaki site adı (SNI) gizli olabilir. Bir tarayıcı, paylaşılan bir sunucuya tek bağlantı üzerinden birden fazla site isteyebilir. Ağ geçidi şifreli isteklerin içindeki adları okuyamaz. Kendi DNS'ini kullanan bir uygulama doğrudan gidebilir.

Burada yalnızca DNS modu yoktur. DNS'i zaten değiştirdiyseniz eski değerini geri yükleyin. [Kendi sunucunuzla bir yönlendirici](home-router.tr.md) kullanabilirsiniz. Proxy, kullanıcı ve parola alanları olan uygulamalar için [Home Assistant](home-assistant-vpn.tr.md) rehberine bakın.

### Starlink kullanıyorsanız

Yönlendiricide bir Ethernet bağlantı noktası veya uyumlu bir adaptör gerekir. Bilgisayarı kabloyla bağlayın. TV ona aynı ev ağında ulaşabilmelidir. Yalıtılmış bir misafir ağı, TV'nin denetim sayfasını açmasını engelleyebilir. Aşağıdaki gibi kendi ağ adreslerinizi kullanın. Yönlendiriciyi normal modunda bırakın. Bypass açmanız veya internete bağlantı noktası açmanız gerekmez.

## Kurulum

1. [compose.gateway.yml](../../compose.gateway.yml) dosyasını kablolu Linux bilgisayarınızdaki bir klasöre indirin (Raspberry Pi, mini bilgisayar veya uyumlu NAS).
2. Yanına kablolu ağ kartınız, ev alt ağınız, yönlendirici adresiniz ve kapsayıcı için boş bir adresle bir `.env` dosyası oluşturun (değerleri tek tırnak içine yazın):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Bu bilgisayardaki `ip route` komutu bu sayıları gösterir. `default via 192.168.1.1 dev eth0` satırında yönlendirici `via` sonrasında, kart ise `dev` sonrasındadır. `PW_NET_CARD`, Wi-Fi değil, yönlendiriciye kabloyla bağlı Ethernet arayüzü olmalıdır. Kapsayıcı için kimsenin kullanmadığı bir adres seçin; en iyisi alt ağın sonlarına yakın bir adrestir.

   Anahtarınız veya aboneliğiniz var mı? `PW_VPN_KEY='...'` satırına yazın ve `PW_VPN_STRANGERS` satırını silin.
3. Kapsayıcıyı başlatın: `docker compose -f compose.gateway.yml up -d`.
4. `docker compose -f compose.gateway.yml ps` çıktısı `healthy` gösterene kadar bekleyin.
5. Her cihaz için tam sayıları ve adımları, ayrıca kullanılan sunucunun ülkesini ve gecikmesini yazdırın:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

6. PlayStation, Xbox, Switch, Apple TV, TV (Android TV, Google TV, Samsung veya LG), iPhone, Android ya da Windows cihazınızda ağ ayarlarını açın, **Elle** (veya **Statik**) IP ve DNS seçin ve yukarıdaki komutun gösterdiği dört değeri girin: cihaz IP adresi, alt ağ maskesi (veya önek uzunluğu), ağ geçidi (yönlendirici) ve DNS. iPhone'da önce **IP'yi Yapılandır** içinde **Kaydet** düğmesine dokunun, ardından **DNS'yi Yapılandır** bölümünü açın, eski kayıtları silin, DNS adresini ekleyin ve **Kaydet** düğmesine dokunun.

## TV için adımlar

Menü adları modele ve yıla göre biraz değişebilir. `steps` komutunun yazdırdığı dört sayıyı girin (cihaz IP'si, alt ağ maskesi veya önek uzunluğu, ağ geçidi ve DNS). Hem **Ağ Geçidi** hem de **DNS** kapsayıcının adresini alır.

- **Android TV / Google TV:** TV APK dosyalarını yüklemeye izin veriyorsa [Workbench VPN'i doğrudan TV'ye yüklemek](android-tv.tr.md) daha kolaydır ve Linux bilgisayar gerektirmez. Bunun yerine ev ağ geçidini kullanmak için **Ayarlar → Ağ ve İnternet → Wi-Fi veya Ethernet ağınız → IP ayarları → Statik** yolunu açın. Cihaz IP'si, ağ geçidi, önek uzunluğu (örneğin `24`) ve DNS 1 değerlerini girin.
- **Samsung (Tizen):** **Ayarlar → Genel** (veya **Bağlantı**) **→ Ağ → Ağ Durumu → IP Ayarları** yolunu açın. **IP ayarı** seçeneğini **Elle gir** konumuna (ayrıca gösteriliyorsa **DNS ayarı** seçeneğini de **Elle gir** konumuna) alın ve IP Adresi, Alt Ağ Maskesi, Ağ Geçidi ve DNS Sunucusu değerlerini doldurun.
- **LG (webOS):** **Ayarlar (dişli simgesi) → Tüm Ayarlar → Genel → Ağ** (eski webOS sürümlerinde: **Tüm Ayarlar → Ağ**) yolunu açın. **Kablolu Bağlantı (Ethernet)** veya **Wi-Fi Bağlantısı → Diğer Wi-Fi Ayarları → Gelişmiş Wi-Fi Ayarları → Düzenle** seçin. **Otomatik Olarak Ayarla** seçeneğini kapatın, IP Adresi, Alt Ağ Maskesi, Ağ Geçidi ve DNS Sunucusu değerlerini doldurun, ardından **Bağlan** seçin.
- **Roku:** burada ağ geçidi kullanılamaz. [Roku ağ kurulumu](https://support.roku.com/en-us/article/connect-to-wifi) yalnızca kablolu veya Wi-Fi bağlantısını, ağı ve parolayı sorar; ağ geçidi veya DNS alanı yoktur. Kendi sunucunuzla bir yönlendirici veya [Windows etkin noktası](tv-samsung-lg.tr.md#through-a-windows-computer) kullanın.

## Konsolum gerçekten VPN üzerinden mi gidiyor?

**Tarayıcısı olan bir cihazda** (TV, telefon, bilgisayar) `http://` ve ardından kapsayıcının adresini açın, örneğin `http://192.168.1.250`. Birkaç saniye sonra sayfa şunlardan birini söyler:

- *Bu cihaz VPN üzerinden gidiyor*, ülke ve gecikmeyle birlikte.
- *Bu cihaz VPN üzerinden gitmiyor* ve ne girilmesi gerektiği.
- *Şu an çalışan sunucu yok* ve cihazın kapalı mı yoksa doğrudan mı gittiği.

Sayfa yalnızca bilgi gösterir. Üzerinde basılacak bir şey yoktur ve sadece kapsayıcıyı kullanmasına izin verilen cihazlarda açılır.

Yeşil “VPN çalışıyor” onay işareti, tarayıcı kapsayıcının dahili sayfasına hem adresle hem de adla ulaştığında ve ağ geçidi VPN'e bağlı olduğunda görünür. Bu tarayıcı kurulumunu denetler. Her uygulamayı veya IPv6'yı doğrulayamaz. Sonucu paylaşmak için ekran görüntüsünü yalnızca onay işareti ve üç adımı içeren kutuya kırpın. Cihaz adresi dışarıda kalır.

**Tarayıcısı olmayan bir konsolda**, son on dakikada her cihazın hangi yoldan gittiğini kapsayıcıya sorun:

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

Konsolun adresi ağ ayarlarındadır. Konsolda mağazayı açın ve yeniden bakın: **Through the VPN** altındaki süre taze olmalıdır. **Refused** şifrelemesiz bir bağlantı anlamına da gelebilir: ücretsiz sunucularda kapsayıcı bunu durdurur, çünkü sunucu sahibi içeriği okuyabilir. Liste kapsayıcının belleğinde on dakika kalır ve hiçbir site adı tutmaz.

## Farklı cihazlar için farklı kurallar

Tüm ayarlar `.env` dosyasına yazılır. Bir cihaz adresiyle belirtilir, birden fazla adres virgülle ayrılır. Bu nedenle böyle bir cihaza **sabit adres** verin: cihazda elle girin veya yönlendiricide ayırın. Değişiklikten sonra `docker compose -f compose.gateway.yml up -d` komutunu çalıştırın.

### VPN kesilince TV çalışmaya devam etsin

```sh
PW_VPN_DIRECT_WHEN_DOWN='192.168.1.70'
```

Bir sunucu çalıştığı sürece TV herkes gibi VPN üzerinden gider. Hiçbir sunucu çalışmazken doğrudan internete çıkar, diğer tüm cihazlar ise kapalı kalır. Geçiş yaklaşık bir dakika sürer ve bir sunucu geri gelir gelmez TV yeniden onun üzerinden gider. Doğrudan giderken siteler gerçek adresinizi görür ve sizde engelli olanlar açılmaz.

`PW_VPN_DEVICES` listesinde de yer alan bir cihaz kapalı kalır: o liste "yalnızca VPN üzerinden" anlamına gelir. Kapsayıcının kendisi kapatıldığında onu kullanan hiçbir cihazın interneti olmaz.

### Çocuk modu

```sh
PW_VPN_KIDS='192.168.1.60, 192.168.1.61'
```

Bu cihazlar için kapsayıcı yetişkinlere yönelik siteleri reddeder: herkese açık [Steven Black listesi](https://github.com/StevenBlack/hosts) içindeki yaklaşık 48.000 ad ve altındaki her şey. Listeyi VPN üzerinden indirir ve haftada bir yeniler. Yenileme çalışmazsa eski liste geçerli kalır. İlk başlatmadaki gibi hiç liste yoksa, liste inene kadar bu cihazlar **internetsiz** kalır.

**Bu bir yardımcıdır, garanti değildir.** Yalnızca listedeki adları bilir; bu yüzden yeni bir site, ayrıca arama motorlarındaki, mesajlaşma uygulamalarındaki ve sosyal ağlardaki görseller geçebilir. Bir çocuk bunu mobil internetle, cihazda başka bir VPN veya proxy ile, ağ ayarlarında başka bir adres veya ağ geçidiyle, yönlendiricide hâlâ açık olan IPv6 ile ya da site adlarını gizleyen bir tarayıcıyla aşabilir. Kapsayıcı tek bir cihaz için DNS servisinin aile filtresini de açamaz, çünkü herkes için tek DNS kullanır. Telefonun, konsolun veya TV'nin ebeveyn denetimlerini de ayarlayın.

### Daha az reklam

```sh
PW_VPN_BLOCK_ADS='yes'
```

Tüm cihazlar için kapsayıcı reklam ve takipçi adlarını reddeder; masaüstü uygulamasındaki **Reklamları ve takipçileri engelle** anahtarıyla aynı listeyi kullanır. Bu, reklam engelleyici kurulamayan TV'lerde işe yarar. YouTube'da olduğu gibi videoyla aynı adresten gelen reklamlar kalır. Bir uygulama çalışmayı durdurursa satırı silin.

### Oyunlar

```sh
PW_VPN_UDP='yes'
```

Oyunlar ve sesli aramalar UDP gerektirir ve birçok ücretsiz sunucu bunu taşımaz. Bu ayarla kapsayıcı bağlandıktan sonra çalışan sekiz sunucuya kadar dener ve UDP taşıyan en düşük gecikmeli olanı tutar. Bu yaklaşık yarım dakika sürer ve bu sırada indirmeler kesilebilir. Birisi oynarken sunucuyu değiştirmez. `devices` ve `steps` gecikmeyi gösterir.

## IPv6'yı denetleyin

Kapsayıcı yalnızca IPv4 ile çalışır. Yönlendiriciniz IPv6 dağıtıyorsa cihazlar yönlendiricinin IPv6 adresini ve IPv6 DNS'ini kullanmayı sürdürür; bu nedenle VPN sunucusu çalışmazken bile trafiğin bir kısmı doğrudan yönlendiriciden VPN'in dışına gider.

- **Nasıl anlaşılır:** cihazın ağ ayrıntılarında bir IPv6 adresi veya IPv6 DNS (iki nokta `:` içeren uzun adresler) görünür, IP denetim sitesi VPN ülkesi yerine normal adresinizi veya ülkenizi gösterir ya da hiçbir VPN sunucusu yanıt vermezken siteler açılmaya devam eder.
- **Nasıl düzeltilir:** önce yönlendirici ayarlarından IPv6'yı kapatın (çoğu TV, konsol ve telefonun kendi IPv6 anahtarı yoktur). Windows'ta ağ bağdaştırıcısı özelliklerinden **İnternet Protokolü Sürüm 6 (TCP/IPv6)** seçeneğini de kapatabilirsiniz.

## Bir sunucu durduğunda ve nasıl geri dönülür

Cihazlar onu kullandığı sürece kapsayıcı çalışmaya devam etmelidir. Varsayılan kapalı modda engel, kapsayıcı başladığı ilk andan itibaren (açılış sırasındaki bir iki saniye dışında) devreye girer: hiçbir VPN sunucusu yanıt vermezken o cihazların **IPv4** trafiği doğrudan çıkmak yerine durur. Yönlendiricide veya cihazda IPv6 kapalıysa hiçbir şey doğrudan çıkmaz.

Bir cihazı normal internete döndürmek için IP ve DNS ayarlarını yeniden **Otomatik** konumuna alın (LG'de: **Otomatik Olarak Ayarla** seçeneğini yeniden açın).

Yalnızca TV mi devam etsin, yoksa herkes mi? [VPN kesilince TV çalışmaya devam etsin](#vpn-kesilince-tv-çalışmaya-devam-etsin) bölümüne bakın. `PW_VPN_WHEN_DOWN='direct'` tüm cihazların doğrudan gitmesine izin verir.

Tüm ayarlar ve içeride nasıl çalıştığı: [Docker kurulumu](../automation/docker.md#home-gateway).

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da projeye [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden yazın.
