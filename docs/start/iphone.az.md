---
layout: guide
lang: az
title: "iPhone-unuz: sizə uyğun bir yol"
description: "Ən çoxu üç qısa suala cavab verin və iPhone və ya iPad-də bloklanmış saytları açmaq üçün bütün addımları ilə aydın bir yol alın."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# iPhone-unuz: sizə uyğun bir yol

[English](iphone.md)

App Store-da öz tətbiqimiz yoxdur. Pulsuz sing-box tətbiqini quraşdırıb profilimizi əlavə edin və ya daxili VPN-dən istifadə edin. Başqalarının serverlərinə görə məsuliyyət daşımırıq.

[sing-box · Tənzimlənən profil](iphone-auto-switch.az.md) · [Tətbiqsiz və App Store olmadan](iphone-built-in-vpn.az.md) · [Proxy Workbench-i əsas ekrana əlavə et](iphone-home-screen.az.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>Pulsuz serverlər haqqında:</strong> onları tanımadığınız şəxslər işlədir və hansı saytları açdığınızı görürlər. Pulsuz serverlər vasitəsilə bankınızı açmayın və parol daxil etməyin.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="Sual {done} / {total}" data-done-label="Yolunuz hazırdır" data-next-tpl="Bunu sınayın: {way}" data-announce-tpl="Tövsiyə olunan yol: {way}" data-reset-announce="Cavablar təmizləndi. İlk sualdan başlayın." markdown="1">
<section class="iphone-picker plate" aria-label="iPhone-unuz üçün bir yol seçin" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">Sual 1 / 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>Yenidən başla</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>Yanınızda kompüter var?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Bəli</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Xeyr</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Öz açarınız və ya serveriniz var?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Bəli</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Xeyr</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">Bunun nə olduğunu bilmirəm</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Nəyi açmaq istəyirsiniz?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">Brauzerdə saytlar</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">Bütün tətbiqlər</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">Növbəti addımı görmək üçün yuxarıdakı cavablardan birinə toxunun.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="siyahımızla Hiddify" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Sizə ən uyğun yol</span></p>

## Bir toxunuşla siyahımızla Hiddify

Bu, kompüter olmadan iPhone və ya iPad-dəki bütün tətbiqlər üçün işləyir. App Store-dan bir pulsuz tətbiq quraşdırırsınız və açıq server siyahımızı (hər 3 saatdan bir yoxlanılır) əlavə edirsiniz.

1. [App Store](https://apps.apple.com/app/id6596777532)-dan **Hiddify Proxy & VPN** tətbiqini quraşdırın (tərtibatçı: Holistic Resilience). Pulsuzdur və iOS və ya iPadOS 15.5 və daha yeni versiya tələb edir.
2. Hiddify-ı açın. İlk açılışda **Region** bölməsində hazırda olduğunuz ölkəni, orada yoxdursa **Other** bəndini seçin və **Start** düyməsinə toxunun.
3. iPhone-da tam server siyahımızı əlavə etmək üçün aşağıdakı bir toxunuşlu düyməyə toxunun (yaxud [serverlər səhifəsini](https://proxyworkbench.com/servers.az.html) açıb öz ölkənizdən başqa istənilən ölkənin sətrində **Hiddify** üzərinə toxunun). Hiddify-ın açılmasına icazə verin.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Siyahımızı Hiddify-a əlavə et</a></p>

4. Hiddify **Add profile?** deyə soruşur. **OK** düyməsinə toxunun və siyahı əlavə olunanadək gözləyin.
5. Böyük dairəvi **Tap to connect** düyməsinə toxunun. Hiddify ən sürətli serveri özü seçir.
6. iPhone VPN konfiqurasiyası barədə soruşur: **Allow** düyməsinə toxunun, sonra iPhone-un parol kodunu daxil edin. Bunu yalnız bir dəfə edirsiniz.
7. **Connected** yazısını gözləyin və lazım olan saytı və ya tətbiqi açın.

Sayt yenə açılmırsa, Hiddify öz ölkənizdən bir server seçmiş ola bilər: böyük düymənin altındakı server kartına toxunun və başqa ölkədən server seçin.

Bir toxunuşlu keçid heç nə etmirsə, [serverlər səhifəsini](https://proxyworkbench.com/servers.az.html) açın, **Copy link** düyməsinə toxunun (yaxud yanındakı **mirror** linkini basılı saxlayıb kopyalayın), sonra Hiddify-da yuxarı sağdakı **+** işarəsinə və **Clipboard** bəndinə toxunun. Daha sonra yeni siyahı almaq üçün profil kartındakı iki oxlu düyməyə toxunun. Hiddify-ı başqaları hazırlayır və bu layihə ona nəzarət etmir.

<div class="caution" role="note"><p>Bu pulsuz serverləri tanımadığınız şəxslər işlədir və hansı saytları açdığınızı görürlər. Onlar vasitəsilə parol daxil etməyin və bankınızı açmayın.</p></div>

Ətraflı: [iPhone-da kompütersiz pulsuz VPN](iphone-without-computer.az.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">İşləmir?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Növbəti yolu sınayın</button>
    <button type="button" class="station iphone-prev" hidden>Əvvəlki yol</button>
    <a class="iphone-alt-link" href="it-does-not-work.az.html" hidden>Kömək təlimatını açın</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Sizə ən uyğun yol</span></p>

## Karing (Hiddify işləməyəndə ikinci tətbiq)

Hiddify App Store-unuzda yoxdursa, qoşulmursa və ya aşağıdakı iPhone Shortcuts avtomatlaşdırmasını istəyirsinizsə, **Karing** istifadə edin. Karing pulsuzdur (tərtibatçı: Supernova Nebula LLC, iOS və ya iPadOS 15.0 və daha yeni).

1. App Store-dan [Karing](https://apps.apple.com/app/id6472431552) quraşdırın.
2. iPhone-da [serverlər səhifəsini](https://proxyworkbench.com/servers.az.html) açın və istədiyiniz ölkənin sətrində **Copy link** düyməsinə toxunun (öz ölkənizdən qaçının). GitHub açılmırsa, barmağınızı yanındakı **mirror** linkinin üzərində saxlayıb onu kopyalayın.
3. Karing-i açın və **Accept & Continue** düyməsinə toxunun. Dilinizi seçin və yuxarı sağdakı **Next** düyməsinə toxunun. **Country Or Region** bölməsində hazırda olduğunuz yeri seçin. Başqa heç nəyi dəyişmədən **Next**, son ekranda isə **Done** düyməsinə toxunun. Siyahı əlavə etmə menyusu özü açılır.
4. **Import From Clipboard** düyməsinə toxunun və iPhone soruşarsa, yapışdırmağa icazə verin.
5. **Add Profile Link** ekranında ünvan artıq yazılıb. **Remark** boşdursa, ora istənilən ad yazın. Yuxarı sağdakı təsdiq işarəsinə toxunun, **Added successfully** yazısını gözləyin və **Ok** düyməsinə toxunun.
6. Əsas ekrana qayıtmaq üçün yuxarı soldakı oxa, sonra aşağıdakı qırmızı qalxanlı dairəvi düyməyə toxunun. iPhone VPN konfiqurasiyası barədə soruşanda **Allow** düyməsinə toxunun və parol kodunuzu daxil edin.
7. Qalxan yaşıl olanda lazım olan saytı və ya tətbiqi açın.

VPN-i söndürmək üçün həmin qalxana toxunun. Karing siyahını hər 12 saatdan bir özü yeniləyir. Əl ilə yeniləmək üçün **My Profiles** bölməsini açın və oxlu buluda toxunun. Ödənişli saxta tətbiq quraşdırmamaq üçün App Store-da tərtibatçının adını (Supernova Nebula LLC) yoxlayın.

<div class="caution" role="note"><p>Bu pulsuz serverləri tanımadığınız şəxslər işlədir və hansı saytları açdığınızı görürlər. Onlar vasitəsilə parol daxil etməyin və bankınızı açmayın.</p></div>

Ətraflı: [iPhone-da kompütersiz pulsuz VPN](iphone-without-computer.az.md#hiddify-app-store-unuzda-yoxdursa).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">İşləmir?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Növbəti yolu sınayın</button>
    <button type="button" class="station iphone-prev" hidden>Əvvəlki yol</button>
    <a class="iphone-alt-link" href="it-does-not-work.az.html" hidden>Kömək təlimatını açın</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="öz açarınız" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Sizə ən uyğun yol</span></p>

## Öz açarınız və ya serveriniz

Artıq server linkiniz (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) və ya `https://` abunəliyiniz varsa, onu birbaşa iPhone-da əlavə edin. Kompüter olmadan işləyir və evdən çıxanda da aktiv qalır.

1. Bütün sətri ilk hərfdən son hərfədək kopyalayın.
2. [App Store](https://apps.apple.com/app/id6596777532)-dan **Hiddify Proxy & VPN** quraşdırın (tərtibatçı: Holistic Resilience). App Store-unuzda yoxdursa, [Karing](https://apps.apple.com/app/id6472431552) quraşdırın (tərtibatçı: Supernova Nebula LLC).
3. Hiddify-da yuxarı sağdakı **+** işarəsinə və **Clipboard** bəndinə toxunun (soruşarsa yapışdırmağa icazə verin). Karing-də **My Profiles** (və ya əlavə etmə menyusu) açın, **Import From Clipboard** düyməsinə toxunun, boşdursa **Remark** sahəsinə ad yazın və yuxarı sağdakı təsdiq işarəsinə toxunun.
4. Böyük qoşulma düyməsinə toxunun (Karing-də dairəvi qalxan). iPhone VPN konfiqurasiyası barədə soruşanda **Allow** düyməsinə toxunun və parol kodunuzu daxil edin.
5. Lazım olan saytı və ya tətbiqi açın.

**Login və parollu ödənişli proxy-niz var, yoxsa QR kodu kompüterin hazırlamasını istəyirsiniz?** Kompüterdə Proxy Workbench-i açın, **Internet** (İnternet) seçin, **I have my own proxy** (Öz proxy-m var) basın, sətri yapışdırın və **Check and connect** (Yoxla və qoşul) basın. Sonra **All ways and settings** (Bütün üsullar və ayarlar), **Connect a phone, a TV, a console or a router** (Telefon, televizor, konsol və ya yönləndirici qoşun), **iPhone və Apple TV** və **With my server** (Öz serverimlə) basın. Kodu iPhone kamerası ilə skan edin və səhifədəki addımları izləyin.

Linkinizi məxfi saxlayın: ona sahib olan hər kəs serverinizdən istifadə edə bilər. Hostinq şirkəti və ya proxy satıcısı trafikin hara getdiyini görür. Təlimatlar: [Öz serverinizi qoşun](i-have-a-key.az.md) · [Öz proxy-mlə qoşul](own-proxy.az.md) · [Öz serverinizi qurun](own-server.az.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">İşləmir?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Növbəti yolu sınayın</button>
    <button type="button" class="station iphone-prev" hidden>Əvvəlki yol</button>
    <a class="iphone-alt-link" href="it-does-not-work.az.html" hidden>Kömək təlimatını açın</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="eyni Wi-Fi-də kompüter" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Sizə ən uyğun yol</span></p>

## Eyni Wi-Fi-də kompüter vasitəsilə (bir QR kod)

iPhone-da heç bir tətbiq lazım deyil. Kompüteriniz açıq qalır və VPN bağlantısını ev Wi-Fi şəbəkəsi ilə Safari və əksər tətbiqlərlə paylaşır. Hələ Proxy Workbench yoxdur? [Kompüteriniz üçün yükləyin](https://proxyworkbench.com/download.az.html).

1. Kompüterdə Proxy Workbench-i açın, **Internet** (İnternet) seçin, **Connect** (Qoşulun) basın və **You are connected** (Qoşulmusunuz) yazısını gözləyin.
2. **All ways and settings** (Bütün üsullar və ayarlar), sonra **Connect a phone, a TV, a console or a router** (Telefon, televizor, konsol və ya yönləndirici qoşun), **iPhone və Apple TV** və **Without apps, over this Wi-Fi** (Tətbiqsiz, bu Wi-Fi ilə) basın. QR kod görünəcək.
3. iPhone kamerasını koda tutun və səhifəni açın. Həmin səhifədə **Copy the address** düyməsinə toxunun.
4. iPhone-da **Settings → Wi-Fi** açın və şəbəkənizin yanındakı “i” işarəsinə toxunun.
5. Ən aşağıda **Configure Proxy** açın, **Automatic** seçin, ünvanı **URL** sahəsinə yapışdırın və **Save** düyməsinə toxunun.
6. Telefon səhifəsinə qayıdın və **Check** düyməsinə toxunun.

**Bilməkdə fayda var:** zənglər, oyunlar, poçt və bəzi messencerlər kompüterdən yan keçir (Telegram-ın həmin səhifədə öz düyməsi var). Eyni anda 8-dək cihaz qoşula bilər. Kompüter sönərsə və ya bağlantısı təxminən bir dəqiqə yarımlıq itərsə, iPhone səssizcə birbaşa internetə keçir. **Bitirəndə Configure Proxy bəndini yenidən Off vəziyyətinə gətirin** ki, kompüter sönülü olanda saytlar ilişməsin.

<div class="caution" role="note"><p>Kompüter pulsuz serverlərdən istifadə edirsə, onları tanımadığınız şəxslər işlədir və hansı saytları açdığınızı görürlər. Onlar vasitəsilə parol daxil etməyin və bankınızı açmayın.</p></div>

Ətraflı: [iPhone-u qoşun: üç üsul](phone-iphone.az.md#2-tətbiqsiz-bu-wi-fi-üzərindən).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">İşləmir?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Növbəti yolu sınayın</button>
    <button type="button" class="station iphone-prev" hidden>Əvvəlki yol</button>
    <a class="iphone-alt-link" href="it-does-not-work.az.html" hidden>Kömək təlimatını açın</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="ev şlüzü" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Sizə ən uyğun yol</span></p>

## Ev şlüzü (bütün tətbiqlər, iPhone-da tətbiq olmadan)

Bu, evdə açıq qalan və yönləndiriciyə Ethernet kabeli ilə qoşulan Linux kompüteri üçündür (NAS, Raspberry Pi və ya Docker-li mini kompüter; [tələblərə](home-gateway.az.md#mənə-uyğun-gələcəkmi) baxın). Linux kompüterində Wi-Fi işləmir, Windows və Mac-da Docker isə konteynerə ev şəbəkənizdə öz ünvanını verə bilmir. iPhone-a heç nə quraşdırılmır və ev Wi-Fi şəbəkəsində olanda bütün tətbiqlərin IPv4 trafiki şlüzdən keçir (trafikin yan keçməməsi üçün yönləndiricidə IPv6-nı söndürün).

1. [compose.gateway.yml](../../compose.gateway.yml) faylını Linux kompüterinizdə bir qovluğa yükləyin.
2. Yanında `ip route` nəticəsindəki dəyərlərlə `.env` faylı yaradın (dəyərləri tək dırnaq içinə yazın):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Öz açarınız və ya abunəliyiniz var? Onu `PW_VPN_KEY='...'` içinə yazın və `PW_VPN_STRANGERS` sətrini silin.
3. Konteyneri başladın: `docker compose -f compose.gateway.yml up -d`.
4. `docker compose -f compose.gateway.yml ps` əmri `healthy` göstərənədək gözləyin.
5. iPhone-unuz üçün dəqiq rəqəmləri çap edin:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   Yönləndiriciniz IPv6 paylayırsa, əvvəlcə yönləndirici ayarlarında IPv6-nı söndürün, əks halda trafikin bir hissəsi VPN-dən yan keçər.

6. iPhone-da **Settings → Wi-Fi** açın və ev şəbəkənizin yanındakı “i” işarəsinə toxunun. **Configure IP** açın, **Manual** seçin, yuxarıdakı çıxışdan **IP Address**, **Subnet Mask** və **Router** dəyərlərini daxil edin və **Save** düyməsinə toxunun. Sonra **Configure DNS** açın, **Manual** seçin, köhnə DNS qeydlərini silin, çıxışdakı **DNS** ünvanını əlavə edin və **Save** düyməsinə toxunun.

Evdən çıxanda və ya adi interneti qaytarmaq istəyəndə **Configure IP** və **Configure DNS** bəndlərini yenidən **Automatic** vəziyyətinə keçirin. Heç bir VPN serveri cavab vermirsə, IPv4 trafiki birbaşa çıxmaq əvəzinə dayanır (yönləndiricidə IPv6 sönülü olduqda heç nə birbaşa çıxmır).

<div class="caution" role="note"><p><code>PW_VPN_STRANGERS='yes'</code> olduqda serverləri tanımadığınız şəxslər işlədir və hansı saytları açdığınızı görürlər (ünvan gizlətmə aktiv deyilsə, siyahımızdakı banklar, ödəniş xidmətləri, satıcı hesabları və dövlət xidmətləri birbaşa gedir). Pulsuz serverlər vasitəsilə parol daxil etməyin və bankınızı açmayın.</p></div>

Ətraflı: [Bütün ev üçün VPN: konsol, televizor, iPhone](home-gateway.az.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">İşləmir?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Növbəti yolu sınayın</button>
    <button type="button" class="station iphone-prev" hidden>Əvvəlki yol</button>
    <a class="iphone-alt-link" href="it-does-not-work.az.html" hidden>Kömək təlimatını açın</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## Özü-özünə yansın

Apple-ın **Shortcuts** tətbiqi və **Karing** vasitəsilə seçilmiş tətbiqi açanda iPhone-un VPN-i özü başlatmasını təmin edə bilərsiniz. iOS-un VPN konfiqurasiyasını saxlaması üçün əvvəlcə Karing-in içində ən azı bir dəfə əl ilə qoşulun.

1. iPhone-da **Shortcuts** tətbiqini açın və aşağıdakı **Automation** vərəqinə keçin.
2. Yeni avtomatlaşdırma yaratmaq üçün **+** işarəsinə toxunun, sonra **App** seçin.
3. İstədiyiniz tətbiqi seçin, **Is Opened** işarəsini saxlayın, **Run Immediately** seçin və **Next** düyməsinə toxunun.
4. **New Blank Automation** düyməsinə toxunun, **Karing** axtarın, onun VPN keçid əməliyyatını əlavə edin və **ON** açarını aktiv edin.
5. **Done** düyməsinə toxunun. İndi həmin tətbiqi açmaq Karing-ə qoşulmağı tapşırır. Tətbiqdən çıxanda VPN-i söndürmək üçün **Is Closed** və sönülü açarla ikinci avtomatlaşdırma yaradın.

**Daim qoşulu saxlayın (Connect On Demand):** Karing həmçinin iOS **Connect On Demand** funksiyasını dəstəkləyir. **Settings → VPN** bölməsini açın, **Karing** yanındakı “i” işarəsinə toxunun və **Connect On Demand** (və ya Karing daxilində **Always keep connected**) seçimini yandırın.

**Hiddify haqqında:** Hiddify-ın iOS tuneli tətbiqin içindən başladığı üçün tətbiq açılarkən VPN-i işə salmaq üçün iOS Shortcuts əməliyyatı yoxdur (ayarlarında yalnız kəsintidən sonra yenidən qoşulmaq üçün **Always-on VPN** var). Müəyyən tətbiqi açanda VPN-in başlamasını istəyirsinizsə, **Karing** istifadə edin. Nəzərə alın ki, bəzi iOS versiyalarında Karing-in Shortcuts keçidi vəziyyəti yeniləməyə bilər: belə olarsa, Karing-in içindəki qalxanı yandırın.

</section>

Daha çox iPhone təlimatı: [bütün beş pulsuz tətbiq](iphone-apps.az.md) · [köhnə iPhone (iOS 12–14)](iphone-old.az.md) · [Wi-Fi və ya tətbiqə görə avtomatik başlama](iphone-auto-vpn.az.md) · [bir tətbiq üçün VPN-dən yan keçmək](iphone-exclude-app.az.md) · [iOS yeniləməsindən sonra pozulub](iphone-after-update.az.md) · [şifrələnmiş DNS və Wi-Fi proxy](iphone-dns-proxy.az.md).

Nəsə işləmir? Süni intellektdən soruşun və ya layihəyə [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzərindən yazın.
