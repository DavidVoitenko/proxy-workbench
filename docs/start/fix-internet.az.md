---
layout: guide
lang: az
title: "VPN-dən sonra interneti düzəldin"
description: "Söndürülmüş və ya silinmiş VPN-in Windows, macOS və ya Linux-da arxada nə qoyduğunu tapın, razılıqla ayarları bərpa edin və Windows VPN xəta kodlarını yoxlayın."
entrance: both
order: 6.5
---

# VPN-dən sonra interneti düzəldin

[English](fix-internet.md)

VPN-i söndürdünüz və ya sildiniz, saytlar isə açılmamağa başladı. Başqa proqram arxada proxy və ya DNS ünvanı buraxmış ola bilər. Əvvəlcə VPN tətbiqini söndürmək və ya silmək üçün [İstənilən VPN-i necə söndürmək və ya silmək olar](turn-off-vpn.az.md) səhifəsinə baxın.

**Lazım olan kart: Fix internet after a VPN**

Kompüterdəki proqram hələ Azərbaycan dilində mövcud deyil və ingiliscə göstərilir. Buna görə onun düymələrinin adları burada mötərizədə mənası ilə birlikdə ingiliscə verilir.

## 1. Dəyişiklik etmədən yoxlayın

**Fix internet after a VPN** (VPN-dən sonra interneti düzəldin) kartını açın və **Inspect** (Yoxla) düyməsini basın. Yoxlama kompüterinizdə qalır, heç nəyi dəyişmir və heç bir sayt açmır.

O, bunlara baxır:
- Windows, macOS və Linux-da sistem proxy-si və avtomatik proxy seçimi (PAC və ya WPAD).
- Heç bir DNS xidməti dinləmədiyi halda `127.0.0.1` və ya yararsız ünvana işarə edən DNS ünvanları.
- VPN tətbiqlərinin qoyub getdiyi defolt marşrutlar və şəbəkə adapterləri.
- Tanınmış VPN və proxy alətlərinin fon xidmətləri.
- Proxy mühit dəyişənləri (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `FTP_PROXY`, `NO_PROXY`).
- Windows xidmət proxy-si (WinHTTP) və Windows DNS qaydaları (NRPT).
- Proxy-ni yenidən yandıra biləcək avtobaşlatma tətbiqləri və planlaşdırılmış tapşırıqlar.

Sətrin yanında göstərilən tətbiq adları ipucudur. Əsl səbəb başqa ola bilər.

## 2. Razılıqla düzəltmə və geri qaytarma

Yoxlamadan sonra tətbiq həyata keçirə biləcəyi təhlükəsiz dəyişikliklərin siyahısını göstərir. Sizin əvəzinizə heç nə seçilmir.

1. Siyahını oxuyun və yalnız istədiyiniz addımları işarələyin.
2. **Apply selected** (Seçilənləri tətbiq et) düyməsini basın. Hər addımdan əvvəl tətbiq əvvəlki dəyəri `~/.proxy-workbench/repair/undo.json` faylında saxlayır.
3. Ayarları geri qaytarmaq üçün **Inspect** (Yoxla) basın, saxlanmış addımları işarələyin və **Undo** (Geri qaytar) basın.

Yoxlamanı yenidən işə salmaq heç vaxt saxlanmış ehtiyat nüsxələrini pozmur. Kənar alət ehtiyat nüsxədən sonra ayarı dəyişibsə, tətbiq həm ayara, həm də ehtiyat nüsxəyə toxunmur.

**İş və ya idarə olunan kompüter.** Qrup siyasətləri, MDM profilləri və ya NRPT qaydaları varsa, kart yalnız yoxlama rejiminə keçir. Administratorunuza müraciət edin.

**Proxy Workbench-in özü.** Tətbiqin öz bağlantısı, qoruması və ya bərpası aktivdirsə, öz bərpa axını ilə toqquşmamaq üçün kart yalnız yoxlama aparır. Proxy Workbench-in qurduğu hər şeyi silmək üçün [Tətbiqi silin](remove-the-app.az.md) səhifəsinə baxın.

## 3. Proxy öz-özünə yenidən yanır

Bəzi proqramlar giriş zamanı və ya taymerlə sistem proxy-sini yenidən yandırır. Yoxlama bunları işarələyir:
- **Windows:** adlarında və ya əmrlərində VPN ya da proxy ayarlarını dəyişən komandalar (`ProxyEnable`, `ProxyServer`, `AutoConfigURL`, `winhttp set proxy`, `Set-ItemProperty`, ya da `reg add`) olan avtobaşlatma elementləri və aktiv planlaşdırılmış tapşırıqlar.
- **macOS:** `~/Library/LaunchAgents` qovluğundakı aktiv plist faylları.
- **Linux:** `~/.config/autostart` qovluğundakı aktiv `.desktop` faylları.

Proxy yazdığı qeyd olunan sətirlər əmrin proxy ayarlarını dəyişdiyini göstərir. Startup, Task Scheduler, Login Items və ya masaüstü avtobaşlatma ayarlarını açın, həmin adı tapın və proqramın içində avtomatik proxy quraşdırmasını söndürün.

## 4. WSL 2 və Docker

Hər iki ayar ayrıca təklif olunur və yalnız onları işarələyəndə tətbiq edilir.

- **WSL 2 (Windows 11 build 22621 və ya daha yeni):** `~/.wslconfig` faylında `[wsl2]` altına `dnsTunneling=true` və `autoProxy=true` əlavə edir; şərhləri, sətir sonlarını və digər bölmələri toxunulmaz saxlayır. Tətbiq etdikdən və ya geri qaytardıqdan sonra işinizi saxlayın və WSL-i yenidən başladın.
- **Docker:** `docker run --env-file` üçün `http://host.docker.internal:<port>` ünvanına işarə edən `~/.proxy-workbench/repair/docker-proxy.list` faylı yaradır. Tətbiq heç vaxt Docker giriş məlumatlarını açmır. Linux Engine-də `--add-host=host.docker.internal:host-gateway` əlavə edin. `DOCKER_HOST`, `DOCKER_CONTEXT` və ya `DOCKER_CONFIG` təyin etmisinizsə, həmin ayarları birbaşa Docker-də yoxlayın.

## 5. Windows VPN xəta kodları

Kodu təmir kartındakı **Windows VPN error code** (Windows VPN xəta kodu) sahəsinə daxil edin və ya bu oflayn əmri icra edin:

```sh
proxy-workbench diagnose vpn-error 809
```

Dəstəklənən kodlar:

- **628:** Server bağlantını bitirdi. **Settings → Network & internet → VPN** bölməsini açın. Bağlantını seçin, provayderinizlə ünvanı və VPN növünü yoxlayıb yenidən cəhd edin.
- **691:** Giriş rədd edildi. VPN-də bağlantını seçin → **Advanced options** → **Clear sign-in info**. Məlumatlarınızı yenidən daxil edin. Problem davam edirsə, administratorunuzla giriş icazəsini yoxlayın.
- **720:** Şəbəkə protokolu razılaşdırması alınmadı. Win+R basın, `ncpa.cpl` yazın və VPN xüsusiyyətlərini açın → **Networking**. Provayderinizin tələb etdiyi IPv4 və ya IPv6 protokolunun aktiv olduğunu yoxlayın.
- **789:** L2TP/IPsec təhlükəsizlik razılaşdırması alınmadı. VPN xüsusiyyətlərini açın → **Security** → **Advanced settings**. Administratorunuzla doğrulama üsulunu, sertifikatı və ya paylaşılan açarı yoxlayın.
- **806:** Server cavab verdi, amma tunel alınmadı. PPTP üçün administratordan GRE-ni (protokol 47) yoxlamasını istəyin. Provayderiniz dəstəkləyirsə, VPN ayarlarında başqa növ seçin.
- **809:** VPN serveri vaxtında cavab vermədi. VPN → **Advanced options** → **Edit** bölməsini açın və ünvanı yoxlayın. IPsec üçün administratordan 500 və 4500 UDP portlarını yoxlamasını istəyin.
- **868:** DNS server adını ünvana çevirə bilmədi. VPN → **Advanced options** → **Edit** bölməsini açın və adı yoxlayın. Düzgündürsə, təmir kartında **Inspect** (Yoxla) basın və DNS-i yoxlayın.

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
