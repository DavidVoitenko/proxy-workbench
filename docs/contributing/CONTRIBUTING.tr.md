# Proxy Workbench'e katkıda bulunun

[English](../../CONTRIBUTING.md) · [Русский](CONTRIBUTING.ru.md) · [Українська](CONTRIBUTING.uk.md) · [Deutsch](CONTRIBUTING.de.md) · [Español](CONTRIBUTING.es.md) · [Français](CONTRIBUTING.fr.md) · [Italiano](CONTRIBUTING.it.md) · [Polski](CONTRIBUTING.pl.md) · [Português](CONTRIBUTING.pt.md) · **Türkçe** · [日本語](CONTRIBUTING.ja.md) · [简体中文](CONTRIBUTING.zh-CN.md)

Yardımınız için teşekkürler. Hata bildirimleri, yeni herkese açık proxy kaynakları, çeviriler, belgeler ve kod katkıları memnuniyetle karşılanır.

Sadece kurulum için yardım mı lazım? [Telegram botu](https://t.me/ProxyWorkbenchBot) sizi adım adım yönlendirir. Haberler ve yeni sürümler [Telegram kanalında](https://t.me/ProxyWorkbench).

## Hızlı katkı yolları

**Beş dakikada, kod yazmadan.** GitHub’da yayımladığınız her şey herkese açıktır ve GitHub adınızı gösterir. Bu size zarar verebilecekse paylaşım yapmayın.

- **[Ağınızda çalışıp çalışmadığını bildirin](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml).** Dört seçenek. Yanıtlar [Nerelerde çalışıyor](../readme/README.tr.md#where-it-works) tablosunu oluşturur.
- **[Bir fikir için oy verin](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop)** — yanındaki oka tıklayın veya kendi fikrinizi ekleyin.
- **Kendi kendini güncel tutan ücretsiz proxy veya sunucu [listesi gönderin](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml).**
- **Dilinizde [kulağa tuhaf gelen bir ifadeyi bildirin](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml).**

**Daha fazla vaktiniz varsa**

- **Hata bildirin:** [Formu](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=bug_report.yml) kullanarak işletim sisteminizi, sürümü ve ne olmasını beklediğinizi yazın. **Nasıl çalışır** bölümündeki tanılama bilgileri çok yardımcı olur.
- **Çeviriyi iyileştirin.** [Tek sayfalık çeviri kılavuzunu](../development/translating.md) izleyin. Yardım gereken 12 arayüz sözlüğünü görmek için `python packaging/locale_coverage.py --summary` komutunu çalıştırın.
- **Bir görev alın:** [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) veya [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted) etiketli issue’lara ya da [yol haritasındaki](https://github.com/DavidVoitenko/proxy-workbench/issues/17) maddelere bakın.

Değişikliği kabul edilen herkes bir sonraki sürümün metninde anılır ve ana sayfada gösterilir. Bunu istemiyorsanız pull request’te belirtin. Lütfen [birbirimize nasıl davrandığımızı](../../.github/CODE_OF_CONDUCT.md) okuyun.

## İlk pull request'iniz

1. [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) etiketli bir issue seçin ve başkasının aynı işe başlamaması için yorum bırakın. Her issue’da ilgili dosyalar ve sonucu nasıl kontrol edeceğiniz belirtilir.
2. Depoyu fork edin ve [Geliştirme ortamının kurulumu](#geliştirme-ortamının-kurulumu) bölümündeki adımları uygulayın.
3. Değişikliği yapıp issue’da belirtilen testleri çalıştırın. Örneğin `python -m unittest tests.project.test_feature_map`. Pull request açmadan önce mümkünse tüm test paketini `python packaging/run_tests.py` komutuyla çalıştırın.
4. Kullanıcının değişiklikten önce ve sonra ne göreceğini açıklayan, issue numarasını da belirten bir pull request açın (`Fixes #123`).

Sorularınızı issue altında veya [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions) bölümünde sorabilirsiniz. Rusça veya İngilizce yazabilirsiniz.

## Sponsor bağlantısını yönetme

Bu çalışma kopyasında yapılandırılmış tek finansman platformu [GitHub Sponsors](../../.github/FUNDING.yml). Kullanıcı adı ana deponun sahibine aittir. Yayımlamadan önce sahibin herkese açık ve etkin bir Sponsors profili olduğunu, ayrıca depo için sponsorluğun açıldığını doğrulayın. Bağlantının sıradan bir kullanıcı profiline yönlenmesi bağış kabul edildiğini göstermez. [GitHub'ın sponsor düğmesi yönergelerini](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/displaying-a-sponsor-button-in-your-repository) izleyin. Bir fork'u yönetiyorsanız sponsorluğu açmadan önce alıcıyı kontrol edin. Workbench ödeme almaz, satış ortaklığı teklifleri göstermez ve katkıda bulunanların kullanabileceği kontrolleri değiştirmez.

## Bakım yapanlar için: GitHub sayfası

Dosyalar `packaging/community` klasöründedir. `python packaging/community/setup_github.py` komutu etiketleri, Discussions açılış iletilerini ve ilk görevleri sayfayla karşılaştırır ve hiçbir şeyi değiştirmez. Bir bölümü yazmak için adını belirtip `--apply` ekleyin. Her pazartesi **Where it works** iş akışı ağ bildirimlerini sayar ve README’deki tabloyu ve görselleri yeniler. `invalid` etiketli bildirimler sayım dışı bırakılır. Sürüm metni, commit’lerin sahiplerini kendiliğinden listeler.

## Kılavuzu güncel tutun

Kullanıcının gördüğü davranış değiştiğinde aynı pull request içinde ilgili belgeleri de güncelleyin. Kullanıcının yaptığı işlem değişiyorsa [İngilizce kılavuzu](../program/manual.en.md) ve [Rusça kılavuzu](../program/manual.ru.md) birlikte güncelleyin. Dil değiştirildiğinde okurun aynı yerde kalması için bölüm kimliklerini diller arasında aynı tutun. Yeni özellikler için ilgili kılavuza [belge dizininden](../README.md) bağlantı verin. Geliştirme kopyası gerektiren özellikleri belirtin. Her iki README’deki kurulum yönergelerini gerçek sürümlerle uyumlu tutun.

## Modülleri amacına uygun tutun

En uzun on elle yazılmış kaynak dosyasını listelemek için çalışma kopyasında `python -I -B -S packaging/module_sizes.py` komutunu çalıştırın. Önerilen 2.000 satır sınırını kontrol etmek için aynı komutu `--limit 2000` ile çalıştırın. Takip edilen dosyalardaki fiziksel satırlar sayılır; testler, kataloglar, veriler ve altı [derlenmiş tarayıcı dosyası](../../frontend/README.md) sayılmaz. Sayımdan önce yeni dosyaları hazırlama alanına (stage) alın. İsteğe bağlı sınır, bu boyutu aşan her dosyayı bildirir ve herhangi biri sınırı aşarsa 1 koduyla çıkar. Sürüm yayımlamayı veya birleştirmeyi engellemez.

Büyük modülleri sorumluluklarına göre ayırın. Dışa açık içe aktarmaların (import) çalışmaya devam etmesini sağlayın ve kodu taşımadan önce ve sonra aynı davranış testlerini çalıştırın. İnceleyenlerin iki sürümü karşılaştırabilmesi için davranış değişikliklerini ayrı gönderin.

## Dosyayı doğru klasöre koyun

[Neyin nerede olduğu](../architecture.md), hangi dosyanın hangi klasöre ait olduğunu açıklar. Dalınız veya pull request’iniz bu klasör yapısından eskiyse hiçbir şey kaybolmaz: `main` dalını kendi dalınızla birleştirin ve `python packaging/layout/move.py` komutunu çalıştırın. Komut, yeni dosyalarınızı uygun klasörlere taşır ve içe aktarmaları, yolları ve bağlantıları düzeltir. Birleştirme sizin için zorsa pull request’i olduğu gibi bırakın; biz `packaging/layout/patch.py` ile taşırız.

## Geliştirme ortamının kurulumu

Python 3.11 veya üzeri ve Git kullanın. [API kılavuzu](../automation/api.md), görev gönderme, ilerleme, sonuçlar ve yeniden denemeleri açıklar.

```sh
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m proxy_workbench --version
```

Windows'ta PowerShell üzerinden `.venv\Scripts\Activate.ps1` komutuyla ortamı etkinleştirin. Masaüstü arayüzünü açmak için `python -m proxy_workbench` komutunu çalıştırın.

## Tarayıcı kodu

`index.html`, `style.css`, `app.js`, `personal.js`, `providers.js` ve `vpn-preview.js` dosyalarının kaynaklarını [frontend](../../frontend/README.md) klasöründe düzenleyin. `python -I -B -S frontend/build.py --write` komutunu çalıştırın ve güncellenen kaynak dosyalarla oluşturulan dosyaları birlikte commit edin. Tarayıcıya gönderilen dosyalar, değiştirilmemiş tarayıcı testlerinde de kullanılır. Diğer betikleri ve ek on dil paketini doğrudan `proxy_workbench/ui` altında düzenleyin.

## Doğrulama

CI ile aynı yerel testleri deponun kökünden çalıştırın. Testlerde yapay girdiler, yerel test verileri ve geçici veritabanları kullanılır.

```sh
python packaging/run_tests.py
node --check proxy_workbench/ui/app.js
```

Testler bulunurken ve çalıştırılırken Python socket ve DNS çağrıları loopback ile sınırlandırılır. Uygulama hatayı yakalasa bile dışarıya yapılan bir deneme testleri başarısız kılar. Çalıştırıcının ortamını devralıp `sitecustomize` yükleyen Python alt süreçleri de aynı korumayı kullanır. Node dâhil diğer çalıştırılabilir dosyalar için kendi yerel test verileri gerekir. Tüm süreç ağacını çevrimdışı doğrulamak için işletim sisteminin ağ yalıtımını kullanın.

Normal ağ geçidi testleri taklit edilmiş bir arayüz sağlar ve dinleyici loopback üzerinde hizmet verirken istenen bağlanma adresini kontrol eder. Güvenilir bir ağda gerçek bir özel LAN arayüzünü denemek için ayrıca `python -m unittest tests.support.live_lan.LiveLanRecipeTests` komutunu çalıştırın. Test seçilen arayüzde kısa süreliğine kimlik doğrulamalı bir dinleyici açar; özel bir arayüz yoksa atlandığını bildirir.

Kontrol API’sindeki değişikliklerde ilgili rotaları ve paketlenmiş [OpenAPI belgesini](../../proxy_workbench/openapi.json) birlikte güncelleyin. API’yi `python -m unittest tests.web.api.test_apiv1_service tests.proxies.checks.test_api_combined_run` komutuyla doğrulayın. İsteğe bağlı API dayanıklılık testi macOS ve Linux'ta `python -m tests.support.soak_api --seconds 900` komutuyla çalışır.

## Katkınızın lisansı

Yeni katkılar, değiştirdiğiniz klasörün lisansına tabi olur: `native/android-vpn` içinde GPL-3.0-only, `integrations/n8n`, `integrations/home-assistant`, `examples/` ve `integrations/` içindeki entegrasyon tariflerinde MIT, diğer tüm klasörlerde AGPL-3.0-only.

Bir katkı göndererek proje yazarının (Davyd Voitenko) bunu başka koşullar altında da yayımlamasına izin vermiş olursunuz. Telif hakkınızı ve kendi kodunuzu istediğiniz yerde kullanma hakkınızı korursunuz. Hiçbir şey imzalamanız gerekmez.

- Yalnızca kendinizin yazdığı veya paylaşmaya izninizin olduğu kodları gönderin. Başkasına ait kodlarda yazarı, adresi ve lisansı belirtin.
- `native/android-vpn` klasöründen başka klasörlere kod kopyalamayın: GPL lisansı oraya da geçer. Ters yön serbesttir.
- Yeni bir kitaplık derlemeyi “no known license” uyarısıyla durdurabilir. [Bu durumda ne yapmalı](../program/licences.md#for-contributors).

[Bölümün tamamı İngilizce](../../CONTRIBUTING.md#license-of-your-contribution)

## Pull request'ler

- Her pull request'i tek değişiklikle sınırlayın; test ekleyin veya mevcut testleri güncelleyin.
- Kullanıcının değişiklikten önce ve sonra ne göreceğini açıklayın.
- [CHANGELOG.md](../../CHANGELOG.md) dosyasındaki **Unreleased** bölümüne bir satır ekleyin.
- CI, Linux, macOS ve Windows'ta başarılı olmalı.

## Güvenlik

Güvenlik açıklarını herkese açık issue yerine [GitHub güvenlik bildirimleri](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new) üzerinden özel olarak bildirin.

## Sorumlu kullanım

Katkılar projenin amacına uygun olmalı: mühendislik deneyleri, ulaşılabilirlik ölçümleri ve kalite kontrolleri. [Privacy and responsible use](../privacy.md#before-your-first-check) bölümüne bakın (İngilizce).
