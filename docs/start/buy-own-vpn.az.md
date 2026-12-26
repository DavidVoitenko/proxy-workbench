---
layout: guide
lang: az
title: "Öz təhlükəsiz VPN-iniz: nə almalı və haradan"
description: "Hansı serveri seçməli, qiyməti nə qədərdir, necə ödəməli və bundan sonra nəyə basmalı. Satıcıların qiymətləri tarix və keçidlərlə."
entrance: expert
order: 29
---

# Öz təhlükəsiz VPN-iniz: nə almalı və haradan

[English](buy-own-vpn.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **3.3.3-dən yeni versiya lazımdır.** Nömrə tətbiq səhifəsinin aşağısındadır. [Buraxılışlar siyahısında](https://github.com/DavidVoitenko/proxy-workbench/releases) daha yenisi yoxdursa, bu düymələr hələ tətbiqdə yoxdur.
<!-- {% endcomment %} -->

Kiçik bir server icarəyə götürürsünüz və Proxy Workbench onu yalnız sizin üçün VPN-ə çevirir. İcarə ayda təxminən 2-7 dollar və ya avrodur, tətbiqin özü isə pulsuzdur. Kompüterinizdə terminal lazım deyil. Bəzən hostinq saytındakı server konsoluna bir və ya iki hazır komanda yapışdırmaq lazım gələ bilər.

**Lazım olan düymə: A safe VPN of your own (Öz təhlükəsiz VPN-iniz)**. O, **Tools** (Alətlər) səhifəsində və **Internet → All ways and settings** (İnternet → Bütün yollar və ayarlar) bölməsindədir.

## Sizə lazımdırmı

| | Pulsuz serverlər | Öz serveriniz | Hazır ödənişli VPN |
| --- | --- | --- | --- |
| Qiymət | 0 | ayda təxminən $2-7 və ya €2-7 | satıcıya baxın |
| Quraşdırma | bir düymə | hostinq şirkətində sifariş və tətbiqdə üç addım | adətən onların tətbiqi və hesabı |
| Hansı saytları açdığınızı kim görür | serverin sahibi, tanımadığınız şəxs | hostinq şirkəti serverin hansı ünvanlara qoşulduğunu görə bilər | şirkət; nələri qeyd etdiyini yalnız onun sözlərindən bilirsiniz |
| Ünvandan başqa kim istifadə edir | hər kəs | yalnız siz və açar verdiyiniz şəxslər | digər müştərilər |
| Neçə ölkə | çox, amma həmişə yox | hər server üçün bir | adətən çox |
| Nə baş verə bilər | server istənilən gün yoxa çıxa bilər | ünvan bloklanar və yenisi lazım olar | saytlar ümumi ünvanı tanıyıb rədd edər |

Hələ əmin deyilsiniz? Pulsuz **Connect** (Qoşul) düyməsi ilə başlayın. Pulsuz serverlər parollar, bank və iş üçün deyil: bunlar üçün öz serveriniz və ya etibar etdiyiniz şirkət lazımdır.

Öz serveriniz sizi görünməz etmir. Hostinq şirkəti kimin ödədiyini bilir. Daxil olduğunuz sayt kim olduğunuzu bilir. Ünvan həmişə eynidir və yalnız sizinkidir, ona görə saytlar sizi onunla tanıya bilər.

## Nə almalı

Bu, VPS və ya “virtual server” adlanır. Sifarişdə seçin:

- **Yaddaş:** 1 GB kifayətdir, 512 MB da olar. Daha çoxuna pul verməyə ehtiyac yoxdur.
- **Sistem:** təmiz Ubuntu və ya Debian. Hazır proqramlı obraz (WordPress, LEMP, Plesk) götürməyin: onun veb serveri VPN-ə lazım olan portu tutur. Amazon Lightsail-də bu **OS Only** tabıdır.
- **Ünvan:** öz IPv4 ünvanı. Ən ucuz tariflərdə bəzən yalnız IPv6 olur: onlar uyğun gəlmir.
- **Trafik:** bir nəfər üçün ayda 500 GB adətən kifayətdir. Yüksək keyfiyyətli video saatda bir neçə giqabayt aparır. Bəzi satıcılar serverin qəbul etdiyini və göndərdiyini birlikdə hesablayır: onda 1 TB-dan sizə yarısı qalır. Limitdən yuxarı nə baş verdiyini öyrənin: biri serveri yavaşladır, digəri əlavə pul tutur. Amazon Lightsail-də artıq giqabayt $0.09-dan başlayır və 100 GB serverin özündən baha başa gəlir.
- **Müddət:** saatlıq və ya bir aylıq. Bir illik birdən ödəməyin.
- **SSH açarı:** tətbiqdəki sətri yapışdırın. Onu **Create a key for the server** (Server üçün açar yarat) düyməsi yaradır.

İdarəetmə panelləri, ehtiyat nüsxələr, lisenziyalar və ya ikinci ünvan sizə lazım deyil.

## Hansı ölkə

- **Nə qədər yaxın olsa, bir o qədər sürətlidir.** Qonşu ölkə adətən başqa qitədən yaxşıdır.
- **Lazım olan saytlar orada açılmalıdır.** Süni intellekt və video xidmətləri hər ölkədə işləmir.
- **Ölkənizi gizlətmək istəyirsiniz?** Başqa ölkədə server götürün.
- **Qanunlar fərqlidir.** Yaşadığınız yerdə və serverin yerləşdiyi yerdə nəyə icazə verildiyini yoxlayın. Serveriniz üzərindən edilənlərə görə siz cavab verirsiniz.

Bəzi saytlar, bəzən banklar da data mərkəzlərinin ünvanlarını tanıyır və server yalnız sizin olsa belə rədd edir. Buna görə əvvəlcə bir saatlıq və ya bir aylıq server götürüb lazım olan saytları açın.

## Necə ödəməli və nə soruşurlar

- Əksər satıcılar kart və PayPal qəbul edir. Hamısı kriptovalyuta qəbul etmir.
- Bankınızın kartı xaricdə rədd edilə bilər. Məlumatları daxil etməzdən əvvəl öyrənin: satıcının saytında ödəniş üsulları göstərilir.
- Virtual və əvvəlcədən ödənişli kartlar bəzən rədd edilir.
- Yeni müştəridən telefon nömrəsini təsdiqləmək və ya sənəd göstərmək istəyə bilərlər. Həqiqi məlumatlarınızı verin: başqasının və ya uydurma məlumatlarla verilən sifariş ləğv edilə bilər.
- Sifariş verərkən VPN və proxy-ni söndürün. Bəzi satıcılar bunu tələb edir.

## Ucuz sınamağın yolu

1. Saatlıq ödəniş seçin. Bir axşamlıq server bir neçə sentə başa gəlir.
2. Onu qurun və lazım olan saytları açın.
3. Uyğun deyil? Hostinq şirkətinin saytında serveri **Silin**. Yalnız söndürülmüş server yenə də pul aparır.

Saatlıq ödəniş yoxdur? Pulu geri qaytarıb-qaytarmadıqlarını oxuyun və bir aylıq götürün.

## Server satıcıları

**Buna görə pul almırıq və heç kimi xüsusi tövsiyə etmirik.** Keçidlər sadədir və bizə heç nə gətirmir. Satıcılar əlifba sırası ilə düzülüb.

Cədvəldə yoxlama günü bütün bunlara cavab verən tanınmış satıcılar var:

- qiymət onların öz səhifəsindədir və hesabsız görünür;
- vergidən əvvəl ayda ən çox $7 və ya €7 olan, ən azı 512 MB yaddaş, Ubuntu və ya Debian və öz IPv4 ünvanı olan tarif var;
- bu, illik öhdəlik olmadan bir ayın qiymətidir;
- saytlarında ödəniş üsulları göstərilir.

Cədvəldə olmaması pis demək deyil. Biz saytları oxumuşuq və bu satıcılardan heç nə almamışıq.

<!-- sellers: day -->

Qiymətləri və qaydaları satıcıların saytlarında 23 dekabr 2026 tarixində oxuduq. O vaxtdan dəyişmiş ola bilər: ödənişdən əvvəl satıcının səhifəsinə baxın.

<!-- /sellers: day -->

<!-- sellers: servers -->

| Satıcı | Uyğun gələn ən kiçik tarif | Harada | Necə ödəməli | Nə soruşurlar | Necə sınamalı |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu), ABŞ [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 GB: 1 GB yaddaş, trafik 1 TB. Ayda **$5**, saatı $0.0075 | ABŞ, Kanada, Avropanın 7 ölkəsi, Hindistan, İndoneziya, Yaponiya, Sinqapur, Avstraliya, Braziliya | Kartlar, PayPal, Google Pay | Telefon nömrəsi: kod SMS ilə gəlir | Saatlıq. Hesabda qalan məbləğ sorğu ilə qaytarılır: hesabı ilk 7 gündə bağlasanız hamısı, sonra $5 çıxılmaqla |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/), ABŞ [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux, 512 MB: 512 MB yaddaş, trafik 1 TB, giriş və çıxış birlikdə. Ayda **$5**, saatı $0.0067. $3.50-lıq tarifdə IPv4 yoxdur və uyğun deyil | ABŞ, Kanada, Avropanın 6 ölkəsi, Asiya və Avstraliyada 8 yer, Braziliya | Əksər kredit kartları | Kodlu telefon nömrəsi, ünvan, ödəniş üsulu | Saatlıq. AWS yeni müştərilərə $200-a qədər kredit vəd edir |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/), Almaniya [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4: 8 GB yaddaş, sabit limiti olmayan trafik, “ədalətli istifadə”. Ayda **€6.40**. Bir aylıq ödəyəndə əlavə birdəfəlik €2; vergi ölkənizdən asılıdır | Avropa, Amerika, Asiya, Avstraliya | Kartlar, PayPal. Avro ilə bank köçürməsi və Skrill də var. Kriptovalyuta yoxdur | Oxuduğumuz səhifələrdə tapılmadı | Fiziki şəxs ilk 14 gündə imtina edə bilər |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets), ABŞ [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB: 512 MB yaddaş, trafik 500 GB. Ayda **$4**, saatı $0.00595 | ABŞ, Kanada, Niderland, Almaniya, Böyük Britaniya, Hindistan, Sinqapur, Avstraliya | Kartlar, PayPal, Google Pay, Apple Pay, Alipay; stablecoin hamı üçün deyil. Virtual və əvvəlcədən ödənişli kartlar yoxdur | Ödəniş üsulu. PayPal: $5 yoxlama ödənişi | Saniyəlik. Pul qaytarılmır |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/), Almaniya [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02: 1 GB yaddaş, trafik 20 TB, Sinqapurda 500 GB. Ayda **€5.49**, saatı €0.0088. IPv4 ilə, ƏDV-siz, Finlandiyada. Almaniyada €6.49, Sinqapurda €7.99. Həmin gün Cost-Optimized xəttinin tarifləri “mövcud deyil” kimi işarələnmişdi | Almaniya, Finlandiya, Sinqapur; ABŞ daha bahadır | Kartlar, PayPal, SEPA debeti, bank köçürməsi. Apple Pay və kriptovalyuta yoxdur | Pasport və ya şəxsiyyət vəsiqəsi, yaxud öz kartınızla əvvəlcədən ödəniş istəyə bilərlər. VPN-siz qeydiyyat tələb edir | Saatlıq |
| [IONOS](https://www.ionos.com/servers/vps-usa), Almaniya [2](https://www.ionos.com/servers/vps) | VPS S+: 2 GB yaddaş, limitsiz trafik. Ayda **$6**. ABŞ saytında; vergi əlavə oluna bilər | ABŞ, Böyük Britaniya, Almaniya, İspaniya | Visa, Mastercard, American Express, Discover, PayPal (ABŞ saytı) | Oxuduğumuz səhifələrdə tapılmadı | 30 gün ərzində pul geri qaytarılır. İstənilən vaxt ləğv edə bilərsiniz |
| [Kamatera](https://www.kamatera.com/pricing/), ABŞ və İsrail [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 GB: 1 GB yaddaş, trafik 5 TB. Ayda **$4** | ABŞ, Kanada, Avropanın 7 ölkəsi, İsrail, Honkonq, Yaponiya, Sinqapur, Avstraliya | Sahibinin adı olan kartlar. İlk kart ödənişindən sonra PayPal | Bank yoxlamalı (3-D Secure) kart. Onsuz $10 depozit | Bir server üçün 1 TB trafikə qədər 30 gün pulsuz; kart lazımdır. Əvvəl silməsəniz, ödəniş özü başlayır. Cari ay qaytarılmır |
| [LunaNode](https://www.lunanode.com/pricing), Kanada [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s: 1 GB yaddaş, trafik 1 TB. Ayda **$3.50**, saatı $0.00486 | Kanada (Toronto) | Kartlar, PayPal, Bitcoin | VPN və ya proxy olmadan qeydiyyat tələb edir. Özünüz üçün VPN olar, açıq VPN yox | Saatlıq, əvvəlcədən ödənişlə. Qalan məbləğ sorğu ilə qaytarılır |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/), Fransa [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1: 4 GB yaddaş, limitsiz trafik, Asiyada 500 GB. Ayda **€4.49**. Aylıq ödənişdə, ƏDV-siz, İrlandiya üçün. Səhifədəki €3.81 isə 12 ay öhdəlik götürənlər üçündür (keçid 6 açıq qiymət siyahısıdır). Həmin gün bu tarif satışda yox idi | Avropa, ABŞ, Hindistan, Sinqapur, Avstraliya | Kartlar, PayPal | Sifarişi əllə yoxlaya və sənəd istəyə bilərlər | Fiziki şəxs ilk 14 gündə imtina edə bilər; istifadə olunan günlər tutulur |
| [Vultr](https://www.vultr.com/pricing/), ABŞ [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 GB: 1 GB yaddaş, trafik 1 TB. Ayda **$5**, saatı $0.007. IPv4 ilə 512 MB $3.50-dır, yalnız Nyu-York yaxınlığında. $2.50-lıq tarifdə IPv4 yoxdur. Rəqəmlər açıq tarif siyahısındandır (keçid 2): qiymət səhifəsi bizə açılmadı | Altı qitədə 31 şəhər | Kartlar, PayPal, Alipay, UnionPay, BitPay ilə kriptovalyuta | E-poçt ünvanı və ödəniş üsulu | Saatlıq. Pul qaytarılmır |
| [Webdock](https://webdock.io/en/pricing), Danimarka [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential: 2 GB yaddaş, 1 TB çıxış trafiki. Ayda **€2.15** | Danimarka | Kartlar, PayPal | Oxuduğumuz səhifələrdə tapılmadı | Ən qısa müddət bir aydır. Pul qaytarılmır |

<!-- /sellers: servers -->

Adın yanındakı rəqəmlər bunları oxuduğumuz digər səhifələrə aparır.

**İstifadəçi adı.** Tətbiq bunu soruşur. Satıcıların saytlarında belə göstərilir:

<!-- sellers: logins -->

- Amazon Lightsail: `ubuntu` və ya `admin` (Debian)
- Contabo: `root`
- DigitalOcean: `root`
- Hetzner: `root`. Saytdakı konsol parol soruşur: **Rescue → Reset Root Password** parolu verir
- LunaNode: `ubuntu` və ya `debian`
- OVHcloud: `ubuntu` və ya `debian`
- Vultr: `root`
- Webdock: boş serverdə istifadəçini paneldə özünüz yaradırsınız (**Shell Users**): ona açarı verin və **Passwordless Sudo** yandırın. `admin` yalnız veb serverli obrazlardadır və onlar uyğun gəlmir

<!-- /sellers: logins -->

Digərləri üçün server haqqında məktuba baxın. Çox vaxt `root` olur.

## Pis satıcının əlamətləri

- Qiymət cədvəldəkilərdən qat-qat aşağıdır və ya “bir ödənişlə ömürlük” deyilir.
- Saytda şirkətin adı, ünvanı və pulun qaytarılması qaydaları yoxdur.
- Yalnız kriptovalyuta və ya fiziki şəxsə köçürmə tələb edirlər.
- “Tam anonimlik”, “hər şeyə icazə var” və ya “heç vaxt bloklanmır” vəd edirlər.
- Boş server əvəzinə hazır açar və ya “quraşdırılmış VPN server” satırlar: giriş satıcıda qalır.
- E-poçtunuzun parolunu və ya açar faylınızı istəyirlər. Həqiqi hostinq şirkətinə yalnız `ssh-ed25519` ilə başlayan sətir lazımdır.

## Aldıqdan sonra: üç addım

1. **Alın.** Tətbiqdə **All ways and settings → A safe VPN of your own** (Bütün yollar və ayarlar → Öz təhlükəsiz VPN-iniz) açın və **Create a key for the server** (Server üçün açar yarat) düyməsini basın. Sətri sifarişin “SSH key” sahəsinə kopyalayın. Server artıq var və ya belə sahə yoxdur? Komandanı kopyalayın və hostinq saytındakı server konsoluna yapışdırın.
2. **Ünvanı yapışdırın.** O, `203.0.113.5` kimi görünür və hostinq panelində və ya məktubdadır. İstifadəçi adını yoxlayın.
3. **Qurun.** Tətbiq serverdə nələrin dəyişəcəyini və serverin barmaq izini göstərir. Barmaq izini hostinq saytındakı ilə müqayisə edin. Orada yoxdur? Yanında onu server konsolunda göstərən komanda var. Eynidir? **Set up the server** (Serveri qur), sonra **Connect** (Qoşul) düyməsini basın.

Telefon: quraşdırmadan sonra **Show the code to a phone** (Kodu telefona göstər) düyməsini basın və kameranı ona tutun. Ətraflı: [Android](phone-android.az.md), [iPhone](phone-iphone.az.md).

## İşləmirsə

- **“Server tətbiqi içəri buraxmadı.”** İstifadəçi adını və açarı yoxlayın. **Create a key for the server** (Server üçün açar yarat) düyməsini yenidən basın: eyni açardır. Komandanı server konsoluna yapışdırın. Tətbiqdəki ad konsola daxil olduğunuz adla eyni olmalıdır.
- **Konsol parol soruşur.** O, hostinq panelində və ya server haqqında məktubdadır və çox vaxt orada sıfırlana bilər. Konsol mətni yapışdırmır? Komandanı əllə yazın.
- **“Server qurulub, amma buradan cavab vermir.”** Hostinq saytının öz firewall-u var. Tətbiqin göstərdiyi portları orada açın. Amazon Lightsail əvvəlcə Ubuntu və Debian üçün yalnız 22 və 80 portlarını açır.
- **“Bu server uyğun deyil”** və ya **“Serverdə başqa proqram artıq portu tutur.”** Hostinq panelində ona yenidən təmiz Ubuntu və ya Debian quraşdırın. Serverdə olan hər şey silinəcək.
- **Lazım olan sayt rədd edir.** Başqa ölkə və ya başqa satıcı sınayın. Süni intellekt xidmətləri üçün [ayrı yoxlama](ai-services.az.md) var.
- **Artıq lazım deyil.** Hostinq saytında serveri silin, yoxsa ödəniş davam edər.

Digər suallar: [Öz serverinizi qurun](own-server.az.md).

## Təhlükəsiz saxlamaq üçün

- **Sistemi ayda bir dəfə yeniləyin.** Tətbiq bunu etmir. Server konsolunda `sudo -i`, sonra `apt update && apt upgrade` yazın və hostinq panelində serveri yenidən başladın.
- **Hostinq şirkətindəki hesabınızı qoruyun.** Ona daxil olan şəxs serverin sahibi olur. Başqa yerdə istifadə etmədiyiniz parol seçin və iki addımlı girişi yandırın.
- **Açar faylını və ya server parolunu heç kimə verməyin.** Dostunuz üçün tətbiqdən kod və ya keçid kifayətdir. Dostunuzun serveriniz üzərindən etdikləri sizdən soruşulacaq.

## VPN deyil, proxy lazımdırsa

Proxy bir proqramın və ya bir brauzer profilinin ünvanını dəyişir. Kompüterin etdiyi hər şeyi şifrələmir. Satıcı onun üzərindən hansı saytları açdığınızı görür. İstifadəçi adı və parolu olan proxy alın: onlarsız ünvanı öyrənən hər kəs istifadə edə bilər.

| Növ | Nədir | Nə üçündür | Ədalətli qiymət |
| --- | --- | --- | --- |
| Data mərkəzi | serverin ünvanı | sürətli və ucuz: qiymət yoxlamaq, skriptlər, sərt qoruması olmayan saytlar | öz ünvanınız üçün ayda təxminən $0.5-2.5; yüz ümumi ünvan təxminən $3 |
| Ev (residential) | ev bağlantısının ünvanı | data mərkəzlərini rədd edən saytlar | giqabayta görə təxminən $1-8 |
| Mobil | mobil şəbəkənin ünvanı | ən sərt saytlar; digərləri üçün adətən israfdır | giqabayta görə $2-dan və ya bir ünvan üçün gündə təxminən $10 |

Ümumi proxy-lər ucuzdur, amma sayt onları başqalarına görə bağlamış ola bilər. Ev proxy-ləri giqabaytla hesablanır: video onlarla baha başa gəlir. Satıcıdan ev ünvanlarının haradan gəldiyini və sahiblərinin razılıq verib-vermədiyini soruşun.

### Proxy satıcıları

Seçim eynidir: öz səhifəsində hesabsız qiymət, zəngsiz və müqaviləsiz kiçik ilk sifariş, saytda ödəniş üsulları. Saytında yalnız şirkətlərə satdığını yazan satıcılar burada yoxdur. **Buna görə pul almırıq və heç kimi xüsusi tövsiyə etmirik.**

<!-- sellers: proxies -->

| Satıcı | Data mərkəzi | Ev | Mobil | Necə ödəməli | Nə soruşurlar | Necə sınamalı |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | GB üçün $0.50 | GB üçün $1 | GB üçün $2 | Kartlar, Google Pay, Apple Pay, Alipay; şəxsiyyət yoxlamasından sonra kriptovalyuta | Kriptovalyuta ilə ödəyirsinizsə, sənəd | İlk sifariş $5, sonrakıların hamısı $50-dan. Satıcı ilk sifariş üçün 7 gün ərzində qaytarma vəd edir; kriptovalyuta geri göndərilmir |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | Ayda $3.50-a 100 ümumi | GB üçün $4 | GB üçün $8; həmin gün endirimlə $4 | Kartlar, PayPal, Google Pay, Apple Pay, Alipay, kriptovalyuta (hər növ üçün deyil) | Oxuduğumuz səhifələrdə tapılmadı | 3 gün və 100 MB pulsuz, sonra tarif özü başlayır. 20%-dən çox işlədilməyibsə 14 gündə qaytarılır |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 30 günə $9-a 5 öz ünvanı | GB üçün $7.35 | Bir ünvan üçün gündə $10.11 və ya 30 günə $130 | Kartlar, PayPal, Google Pay, Apple Pay, Alipay, kriptovalyuta | PayPal ilə: şəxsiyyət təsdiqi | Ev proxy-ləri: işləmirsə və 100 MB-dan çox işlədilməyibsə 24 saatda qaytarılır. Kriptovalyuta geri göndərilmir |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | Ayda bir ünvan üçün $1 | GB üçün $5 | GB üçün $7.50 | Kartlar, PayPal, Google Pay, Apple Pay. Kriptovalyuta yoxdur | Hamı forma doldurur: şirkət adı, əlaqə, məqsəd. Satıcı ən azı dörddə birini rədd etdiyini yazır | Ən kiçik tarif ayda $15, qaytarma yoxdur. Pulsuz sınaq yalnız sorğu ilə |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | Bir ünvan üçün $0.49-dan; müddət sifarişdə yazılır | GB üçün $3.50 | Bir ünvan üçün $10-dan; müddət sifarişdə yazılır | Kartlar, PayPal, kriptovalyuta | Oxuduğumuz səhifələrdə tapılmadı | İşləmirsə 24 saatda pul qaytarılması və ya başqa proxy |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | 5 ünvandan başlayaraq ABŞ-da ayda bir ünvan üçün $2.50 | GB üçün $3.50 | Ayda $250-dan | Kartlar, PayPal. Kriptovalyuta yoxdur | Oxuduğumuz səhifələrdə tapılmadı | Kartsız pulsuz sınaq. Data mərkəzi: 2 gündə qaytarma |
| [Webshare](https://www.webshare.io/pricing) | Ayda $2.99-a 100 ümumi | GB üçün $3.50 | tapılmadı | Kartlar; telefonda Google Pay və Apple Pay | Oxuduğumuz səhifələrdə tapılmadı | Kartsız ayda 10 ümumi ünvan və 1 GB pulsuz. Az trafiklə 2 gündə qaytarma |

<!-- /sellers: proxies -->

Təxmin etməmişik: “tapılmadı” o deməkdir ki, oxuduğumuz səhifələrdə belə qiymət yoxdur. Vergi əlavə oluna bilər.

### Böyük sifarişdən əvvəl yoxlayın

1. Ən kiçiyini alın: bir ünvan, bir giqabayt və ya bir gün.
2. Kompüterdə **I have my own proxy** (Öz proxy-m var) düyməsini basın, Android-də **Daha çox → Öz serveriniz və ya proxy** açın. Satıcının sətrini yapışdırın və **Check and connect** / **Yoxlayın və qoşulun** basın.
3. [Sürət və təmizlik](../vpn/speed-and-cleanliness.md) səhifəsində ölkəyə, sürətə və ünvanı göstərən siyahılara baxın.
4. Lazım olan saytı açın. Bir-iki gün işləyir? Onda daha çox alın.

İşləmir? Dərhal satıcıya yazın: çox vaxt pulu geri almaq üçün cəmi bir və ya iki gününüz olur.

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) ya da [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən layihəyə yazın.
