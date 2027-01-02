---
layout: guide
lang: pl
title: "Własny bezpieczny VPN: co i gdzie kupić"
description: "Jaki serwer wybrać, ile kosztuje, jak zapłacić i co potem nacisnąć. Ceny sprzedawców z datą i odnośnikami."
entrance: expert
order: 29
---

# Własny bezpieczny VPN: co i gdzie kupić

[English](buy-own-vpn.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Potrzebujesz wersji nowszej niż 3.3.3.** Numer znajduje się na dole strony aplikacji. Jeśli na [liście wydań](https://github.com/DavidVoitenko/proxy-workbench/releases) nie ma nowszej wersji, tych przycisków jeszcze nie ma w aplikacji.
<!-- {% endcomment %} -->

Wynajmujesz mały serwer, a Proxy Workbench zamienia go w VPN tylko dla Ciebie. Wynajem kosztuje około 2–7 dolarów lub euro miesięcznie, sama aplikacja jest darmowa. Nie potrzebujesz terminala na komputerze. Możliwe, że trzeba będzie wkleić jedną lub dwie gotowe komendy do konsoli serwera na stronie firmy hostingowej.

**Potrzebny przycisk: Bezpieczny, własny VPN**. Znajdziesz go na stronie **Narzędzia** oraz w **Internet → Wszystkie sposoby i ustawienia**.

## Czy go potrzebujesz

| | Darmowe serwery | Własny serwer | Gotowy płatny VPN |
| --- | --- | --- | --- |
| Cena | 0 | około 2–7 USD lub 2–7 EUR miesięcznie | sprawdź u sprzedawcy |
| Konfiguracja | jeden przycisk | zamówienie u firmy hostingowej i trzy kroki w aplikacji | zwykle ich aplikacja i konto |
| Kto widzi otwierane strony | właściciel serwera, nieznajomy | firma hostingowa widzi adresy, z którymi łączy się serwer | firma; co zapisuje, wiesz tylko z jej własnego opisu |
| Kto jeszcze korzysta z adresu | każdy | tylko Ty i osoby, którym dasz klucz | inni klienci |
| Liczba krajów | wiele, ale nie zawsze | jeden na każdy serwer | zazwyczaj wiele |
| Co może się zdarzyć | serwer może zniknąć każdego dnia | adres zostanie zablokowany i trzeba będzie znaleźć nowy | strony rozpoznają wspólny adres i odmówią dostępu |

Nie masz pewności? Zacznij od darmowego przycisku **Połącz**. Darmowych serwerów nie używaj do haseł, banku ani pracy. Do tego potrzebujesz własnego serwera albo firmy, której ufasz.

Własny serwer nie czyni Cię niewidzialnym. Firma hostingowa wie, kto płaci. Strona, na której się logujesz, wie, kim jesteś. Adres jest zawsze taki sam i należy tylko do Ciebie, więc strony mogą Cię po nim rozpoznawać.

## Co kupić

Taki serwer nazywa się VPS, czyli „serwer wirtualny”. W zamówieniu wybierz:

- **Pamięć:** 1 GB wystarczy, 512 MB też da radę. Nie ma powodu płacić za więcej.
- **System:** czysty Ubuntu lub Debian. Nie wybieraj obrazu z gotowymi programami (WordPress, LEMP, Plesk): jego serwer WWW zajmuje port potrzebny VPN. W Amazon Lightsail wybierz kartę **OS Only**.
- **Adres:** własny adres IPv4. Najtańsze plany czasem oferują tylko IPv6, który się nie nadaje.
- **Transfer:** jednej osobie zwykle wystarczy 500 GB miesięcznie. Film w wysokiej rozdzielczości zużywa kilka gigabajtów na godzinę. Niektórzy sprzedawcy zliczają razem dane odbierane i wysyłane przez serwer: wtedy z 1 TB zostaje Ci połowa. Sprawdź, co się stanie po przekroczeniu limitu: jeden sprzedawca spowalnia serwer, inny pobiera opłatę. W Amazon Lightsail każdy dodatkowy gigabajt kosztuje od 0,09 USD, a 100 GB kosztuje więcej niż sam serwer.
- **Okres:** rozliczenie godzinowe albo jeden miesiąc. Nie płać od razu za cały rok.
- **Klucz SSH:** wklej wiersz z aplikacji. Tworzy go przycisk **Utwórz klucz do serwera**.

Nie potrzebujesz paneli sterowania, kopii zapasowych, licencji ani drugiego adresu.

## Który kraj wybrać

- **Im bliżej, tym szybciej.** Sąsiedni kraj zwykle sprawdzi się lepiej niż inny kontynent.
- **Potrzebne strony muszą się tam otwierać.** Usługi AI i wideo nie działają w każdym kraju.
- **Chcesz ukryć swój kraj?** Wybierz serwer w innym.
- **Przepisy są różne.** Sprawdź, co jest dozwolone w miejscu, w którym mieszkasz, i w kraju serwera. Odpowiadasz za wszystko, co przechodzi przez Twój serwer.

Niektóre strony, a czasem też bank, rozpoznają adresy centrów danych i odmawiają dostępu, nawet gdy serwer należy tylko do Ciebie. Dlatego najpierw wynajmij serwer na godzinę albo miesiąc i sprawdź potrzebne strony.

## Jak zapłacić i o co mogą poprosić

- Większość sprzedawców przyjmuje karty i PayPal. Nie wszyscy przyjmują kryptowaluty.
- Karta Twojego banku może nie działać za granicą. Zanim podasz dane, sprawdź dostępne sposoby płatności na stronie sprzedawcy.
- Czasami nie przyjmują kart wirtualnych i przedpłaconych.
- Nowy klient czasem musi potwierdzić numer telefonu albo pokazać dokument. Podaj prawdziwe dane: zamówienie z cudzymi lub zmyślonymi danymi może zostać anulowane.
- Na czas zamówienia wyłącz VPN i proxy. Niektórzy sprzedawcy tego wymagają.

## Jak tanio wypróbować

1. Wybierz płatność za godzinę. Serwer na jeden wieczór kosztuje kilka centów.
2. Skonfiguruj go i otwórz potrzebne strony.
3. Nie pasuje Ci? Naciśnij **Usuń** na stronie firmy hostingowej. Wyłączony serwer nadal kosztuje.

Nie ma rozliczenia godzinowego? Sprawdź, czy sprzedawca zwraca pieniądze, i wybierz jeden miesiąc.

## Sprzedawcy serwerów

**Nie dostajemy za to pieniędzy i nikogo szczególnie nie polecamy.** Odnośniki są zwykłe, nic na nich nie zarabiamy. Sprzedawcy są wymienieni alfabetycznie.

W tabeli są znani sprzedawcy, którzy w dniu sprawdzania spełniali wszystkie warunki:

- cena jest na ich własnej stronie i można ją zobaczyć bez konta;
- mają plan do 7 USD lub 7 EUR miesięcznie przed podatkiem, z co najmniej 512 MB pamięci, systemem Ubuntu lub Debian i własnym adresem IPv4;
- podana cena dotyczy miesiąca, bez zobowiązania na rok;
- na stronie wymieniono dostępne sposoby płatności.

Brak w tabeli nie oznacza, że sprzedawca jest zły. Przeczytaliśmy strony tych firm, ale niczego u nich nie kupiliśmy.

<!-- sellers: day -->

Ceny i zasady na stronach sprzedawców sprawdziliśmy 23 grudnia 2026 roku. Mogły się od tego czasu zmienić. Przed płatnością sprawdź stronę sprzedawcy.

<!-- /sellers: day -->

<!-- sellers: servers -->

| Sprzedawca | Najmniejszy odpowiedni plan | Lokalizacje | Sposoby płatności | O co proszą | Jak wypróbować |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu), USA [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 GB: 1 GB pamięci, transfer 1 TB. **5 USD** miesięcznie, 0,0075 USD za godzinę | USA, Kanada, 7 krajów Europy, Indie, Indonezja, Japonia, Singapur, Australia, Brazylia | Karty, PayPal, Google Pay | Numer telefonu: kod przychodzi SMS-em | Rozliczenie godzinowe. Niewykorzystane środki zwracają na prośbę: całość przy zamknięciu konta w ciągu pierwszych 7 dni, później pomniejszoną o 5 USD |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/), USA [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux, 512 MB: 512 MB pamięci, transfer 1 TB łącznie na pobieranie i wysyłanie. **5 USD** miesięcznie, 0,0067 USD za godzinę. Plan za 3,50 USD nie ma IPv4 i się nie nadaje | USA, Kanada, 6 krajów Europy, 8 lokalizacji w Azji i Australii, Brazylia | Większość kart kredytowych | Numer telefonu z kodem, adres, sposób płatności | Rozliczenie godzinowe. AWS obiecuje nowym klientom do 200 USD środków |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/), Niemcy [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4: 8 GB pamięci, transfer bez stałego limitu, zasada „fair use”. **6,40 EUR** miesięcznie. Przy płatności za miesiąc doliczają jednorazowo 2 EUR; podatek zależy od kraju | Europa, Ameryka, Azja, Australia | Karty, PayPal. W euro także przelew bankowy i Skrill. Bez kryptowalut | Nie znaleźliśmy informacji na sprawdzonych stronach | Osoba prywatna może odstąpić od umowy w ciągu pierwszych 14 dni |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets), USA [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB: 512 MB pamięci, transfer 500 GB. **4 USD** miesięcznie, 0,00595 USD za godzinę | USA, Kanada, Holandia, Niemcy, Wielka Brytania, Indie, Singapur, Australia | Karty, PayPal, Google Pay, Apple Pay, Alipay; stablecoiny nie są dostępne dla wszystkich. Bez kart wirtualnych i przedpłaconych | Sposób płatności. Przy PayPal: płatność sprawdzająca w wysokości 5 USD | Rozliczenie sekundowe. Brak zwrotów |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/), Niemcy [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02: 1 GB pamięci, transfer 20 TB, w Singapurze 500 GB. **5,49 EUR** miesięcznie, 0,0088 EUR za godzinę. Z IPv4, bez VAT, w Finlandii. W Niemczech 6,49 EUR, w Singapurze 7,99 EUR. Tego dnia plany Cost-Optimized miały oznaczenie „niedostępny” | Niemcy, Finlandia, Singapur; USA są droższe | Karty, PayPal, polecenie zapłaty SEPA, przelew bankowy. Bez Apple Pay i kryptowalut | Mogą poprosić o paszport lub dowód osobisty albo o przedpłatę własną kartą. Proszą o rejestrację bez VPN | Rozliczenie godzinowe |
| [IONOS](https://www.ionos.com/servers/vps-usa), Niemcy [2](https://www.ionos.com/servers/vps) | VPS S+: 2 GB pamięci, brak limitu transferu. **6 USD** miesięcznie. Cena ze strony dla USA, może dojść podatek | USA, Wielka Brytania, Niemcy, Hiszpania | Visa, Mastercard, American Express, Discover, PayPal (strona dla USA) | Nie znaleźliśmy informacji na sprawdzonych stronach | Zwrot pieniędzy w ciągu 30 dni. Można anulować w dowolnym momencie |
| [Kamatera](https://www.kamatera.com/pricing/), USA i Izrael [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 GB: 1 GB pamięci, transfer 5 TB. **4 USD** miesięcznie | USA, Kanada, 7 krajów Europy, Izrael, Hongkong, Japonia, Singapur, Australia | Karty z nazwiskiem właściciela. PayPal po pierwszej płatności kartą | Karta z weryfikacją bankową (3-D Secure). Bez niej kaucja 10 USD | 30 dni bez opłaty za jeden serwer i do 1 TB transferu; potrzebna karta. Usuń serwer przed końcem okresu, inaczej płatności rozpoczną się automatycznie. Opłata za bieżący miesiąc nie podlega zwrotowi |
| [LunaNode](https://www.lunanode.com/pricing), Kanada [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s: 1 GB pamięci, transfer 1 TB. **3,50 USD** miesięcznie, 0,00486 USD za godzinę | Kanada (Toronto) | Karty, PayPal, Bitcoin | Proszą o rejestrację bez VPN i proxy. Własny VPN jest dozwolony, publiczny nie | Rozliczenie godzinowe, płatność z góry. Niewykorzystane środki zwracają na prośbę |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/), Francja [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1: 4 GB pamięci, brak limitu transferu, w Azji 500 GB. **4,49 EUR** miesięcznie. Przy płatności co miesiąc, bez VAT, w Irlandii. 3,81 EUR podane na stronie to cena przy zobowiązaniu na 12 miesięcy (odnośnik 6 prowadzi do publicznego cennika). Tego dnia plan był niedostępny | Europa, USA, Indie, Singapur, Australia | Karty, PayPal | Mogą ręcznie sprawdzić zamówienie i poprosić o dokumenty | Osoba prywatna może odstąpić od umowy w ciągu pierwszych 14 dni; opłata za wykorzystane dni zostaje |
| [Vultr](https://www.vultr.com/pricing/), USA [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 GB: 1 GB pamięci, transfer 1 TB. **5 USD** miesięcznie, 0,007 USD za godzinę. 512 MB z IPv4 kosztuje 3,50 USD, ale tylko w pobliżu Nowego Jorku. Plan za 2,50 USD nie ma IPv4. Ceny pochodzą z publicznej listy planów (odnośnik 2): strona z cennikiem się nie otworzyła | 31 miast na sześciu kontynentach | Karty, PayPal, Alipay, UnionPay, kryptowaluty przez BitPay | Adres e-mail i sposób płatności | Rozliczenie godzinowe. Brak zwrotów |
| [Webdock](https://webdock.io/en/pricing), Dania [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential: 2 GB pamięci, transfer wychodzący 1 TB. **2,15 EUR** miesięcznie | Dania | Karty, PayPal | Nie znaleźliśmy informacji na sprawdzonych stronach | Najkrótszy okres to miesiąc. Brak zwrotów |

<!-- /sellers: servers -->

Liczby obok nazwy prowadzą do dodatkowych stron, na których znaleźliśmy te informacje.

**Nazwa użytkownika.** Aplikacja o nią zapyta. Na stronach sprzedawców podano:

<!-- sellers: logins -->

- Amazon Lightsail: `ubuntu` lub `admin` (Debian)
- Contabo: `root`
- DigitalOcean: `root`
- Hetzner: `root`. Konsola na stronie prosi o hasło: **Rescue → Reset Root Password** pozwala je ustawić
- LunaNode: `ubuntu` lub `debian`
- OVHcloud: `ubuntu` lub `debian`
- Vultr: `root`
- Webdock: na pustym serwerze utwórz użytkownika w panelu (**Shell Users**): przypisz mu klucz i włącz **Passwordless Sudo**. `admin` występuje tylko na obrazach z serwerem WWW, które się nie nadają

<!-- /sellers: logins -->

W przypadku pozostałych sprzedawców sprawdź wiadomość o serwerze. Najczęściej używa się nazwy `root`.

## Oznaki nieuczciwego sprzedawcy

- Cena jest dużo niższa niż u wszystkich w tabeli albo oferta brzmi „dożywotni dostęp za jedną opłatą”.
- Na stronie nie ma nazwy firmy, adresu ani zasad zwrotów.
- Przyjmują tylko kryptowaluty albo przelew na konto prywatne.
- Obiecują „pełną anonimowość”, „wszystko dozwolone” albo „brak blokad”.
- Sprzedają gotowy klucz lub „skonfigurowany serwer VPN” zamiast pustego serwera: zachowują wtedy do niego dostęp.
- Proszą o hasło do poczty albo plik klucza. Prawdziwa firma hostingowa potrzebuje tylko wiersza zaczynającego się od `ssh-ed25519`.

## Po zakupie: trzy kroki

1. **Kup serwer.** W aplikacji otwórz **Wszystkie sposoby i ustawienia → Bezpieczny, własny VPN** i naciśnij **Utwórz klucz do serwera**. Skopiuj wiersz do pola „SSH key” w zamówieniu. Serwer już działa albo nie ma takiego pola? Skopiuj komendę i wklej ją w konsoli serwera na stronie firmy hostingowej.
2. **Wklej adres.** Wygląda na przykład tak: `203.0.113.5`. Znajdziesz go w panelu firmy hostingowej albo w wiadomości. Sprawdź nazwę użytkownika.
3. **Skonfiguruj serwer.** Aplikacja pokaże, co zmieni na serwerze, oraz jego odcisk. Porównaj go z odciskiem na stronie firmy hostingowej. Nie ma go tam? Obok znajduje się polecenie, które pokaże go w konsoli serwera. Są takie same? Naciśnij **Skonfiguruj serwer**, a potem **Połącz**.

Telefon: po konfiguracji naciśnij **Pokaż kod telefonowi** i skieruj aparat na kod. Więcej informacji: [Android](phone-android.pl.md), [iPhone](phone-iphone.pl.md).

## Jeśli się nie udało

- **„Serwer nie pozwolił aplikacji się połączyć.”** Sprawdź nazwę użytkownika i klucz. Ponownie naciśnij **Utwórz klucz do serwera**: to ten sam klucz. Wklej komendę w konsoli serwera. Nazwa w aplikacji musi być taka jak przy logowaniu do konsoli.
- **Konsola prosi o hasło.** Znajdziesz je w panelu firmy hostingowej albo w wiadomości o serwerze. Często można je tam również zmienić. Konsola nie pozwala wkleić tekstu? Wpisz polecenie ręcznie.
- **„Serwer jest skonfigurowany, ale stąd nie odpowiada.”** Firma hostingowa ma własną zaporę. Otwórz tam porty wskazane przez aplikację. Amazon Lightsail domyślnie otwiera tylko porty 22 i 80 dla Ubuntu i Debiana.
- **„Serwer nie pasuje”** albo **„Inny program na serwerze zajmuje już port potrzebny VPN.”** Zainstaluj na serwerze czysty Ubuntu lub Debian przez panel firmy hostingowej. Usunie to wszystko, co się na nim znajdowało.
- **Potrzebna strona odmawia dostępu.** Wypróbuj inny kraj albo firmę. Usługi AI mają [własny test](ai-services.pl.md).
- **Serwer nie jest już potrzebny.** Usuń go na stronie firmy hostingowej, bo inaczej nadal będziesz płacić.

Masz inne pytania? [Skonfiguruj własny serwer](own-server.pl.md).

## Jak zadbać o bezpieczeństwo

- **Raz w miesiącu aktualizuj system.** Aplikacja tego nie robi. W konsoli serwera wpisz `sudo -i`, potem `apt update && apt upgrade` i uruchom serwer ponownie w panelu firmy hostingowej.
- **Chroń konto w firmie hostingowej.** Kto się do niego dostanie, przejmie serwer. Ustaw hasło, którego nie używasz nigdzie indziej, i włącz logowanie dwuetapowe.
- **Nikomu nie dawaj pliku klucza ani hasła do serwera.** Znajomemu wystarczy kod lub odnośnik z aplikacji. Odpowiadasz za to, co znajomy zrobi przez Twój serwer.

## Jeśli potrzebujesz proxy, a nie VPN

Proxy zmienia adres jednego programu lub profilu przeglądarki. Nie szyfruje całego ruchu z komputera. Sprzedawca widzi strony otwierane przez proxy. Kupuj proxy z loginem i hasłem: bez nich może go użyć każdy, kto pozna adres.

| Rodzaj | Co to jest | Do czego służy | Uczciwa cena |
| --- | --- | --- | --- |
| Centrum danych | Adres serwera | Szybkie i tanie: sprawdzanie cen, skrypty, strony bez ścisłej ochrony | około 0,50–2,50 USD miesięcznie za własny adres; około 3 USD za sto współdzielonych |
| Domowy (rezydencjalny) | Adres domowego łącza | Strony odrzucające centra danych | około 1–8 USD za gigabajt |
| Mobilny | Adres sieci komórkowej | Najbardziej wymagające strony; do pozostałych zwykle nie warto | od 2 USD za gigabajt albo około 10 USD dziennie za adres |

Współdzielone proxy są tańsze, ale strona mogła je zablokować z powodu innych użytkowników. Domowe rozlicza się w gigabajtach, więc oglądanie przez nie filmów szybko podnosi koszt. Zapytaj sprzedawcę, skąd pochodzą domowe adresy i czy ich właściciele wyrazili zgodę.

### Sprzedawcy proxy

Zasady wyboru są takie same: cena na własnej stronie bez konta, małe pierwsze zamówienie bez rozmowy i umowy oraz sposoby płatności podane na stronie. Nie wymieniamy sprzedawców, którzy deklarują sprzedaż wyłącznie firmom. **Nie dostajemy za to pieniędzy i nikogo szczególnie nie polecamy.**

<!-- sellers: proxies -->

| Sprzedawca | Centrum danych | Domowe | Mobilne | Sposoby płatności | O co proszą | Jak wypróbować |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | 0,50 USD za GB | 1 USD za GB | 2 USD za GB | Karty, Google Pay, Apple Pay, Alipay; kryptowaluty po weryfikacji tożsamości | Dokument przy płatności kryptowalutą | Pierwsze zamówienie od 5 USD, kolejne od 50 USD. Sprzedawca obiecuje zwrot za pierwsze w ciągu 7 dni; kryptowalut nie zwraca |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | 100 współdzielonych za 3,50 USD miesięcznie | 4 USD za GB | 8 USD za GB; tego dnia zniżka do 4 USD | Karty, PayPal, Google Pay, Apple Pay, Alipay, kryptowaluty (nie dla każdego rodzaju proxy) | Nie znaleźliśmy informacji na sprawdzonych stronach | 3 dni i 100 MB za darmo, ale potem plan uruchamia się sam. Zwrot w ciągu 14 dni, jeśli wykorzystano najwyżej 20% |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 5 własnych za 9 USD na 30 dni | 7,35 USD za GB | 10,11 USD dziennie albo 130 USD za 30 dni za jeden adres | Karty, PayPal, Google Pay, Apple Pay, Alipay, kryptowaluty | Przy PayPal: potwierdzenie tożsamości | Domowe: zwrot w ciągu 24 godzin, jeśli nie działają i zużyto najwyżej 100 MB. Kryptowalut nie zwracają |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | 1 USD za adres miesięcznie | 5 USD za GB | 7,50 USD za GB | Karty, PayPal, Google Pay, Apple Pay. Bez kryptowalut | Każdy wypełnia formularz: nazwa firmy, dane kontaktowe i przeznaczenie. Sprzedawca pisze, że odrzuca co najmniej jedną czwartą zgłoszeń | Najmniejszy plan za 15 USD miesięcznie, bez zwrotów. Bezpłatny okres próbny tylko na prośbę |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | od 0,49 USD za adres; okres wybierasz w zamówieniu | 3,50 USD za GB | od 10 USD za adres; okres wybierasz w zamówieniu | Karty, PayPal, kryptowaluty | Nie znaleźliśmy informacji na sprawdzonych stronach | Zwrot albo inne proxy w ciągu 24 godzin, jeśli nie działa |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | 2,50 USD miesięcznie za adres w USA, od 5 adresów | 3,50 USD za GB | od 250 USD miesięcznie | Karty, PayPal. Bez kryptowalut | Nie znaleźliśmy informacji na sprawdzonych stronach | Bezpłatny okres próbny bez karty. Centrum danych: zwrot w ciągu 2 dni |
| [Webshare](https://www.webshare.io/pricing) | 100 współdzielonych za 2,99 USD miesięcznie | 3,50 USD za GB | Brak informacji | Karty; Google Pay i Apple Pay na telefonie | Nie znaleźliśmy informacji na sprawdzonych stronach | 10 współdzielonych adresów i 1 GB miesięcznie za darmo, bez karty. Zwrot w ciągu 2 dni przy małym transferze |

<!-- /sellers: proxies -->

Nie zgadujemy: „brak informacji” znaczy, że nie znaleźliśmy danej ceny na sprawdzonych stronach. Może dojść podatek.

### Sprawdź przed większym zamówieniem

1. Kup najmniejszy pakiet: jeden adres, jeden gigabajt albo jeden dzień.
2. Na komputerze naciśnij **Mam własne proxy**, a na Androidzie otwórz **Więcej → Mój własny serwer lub proxy**. Wklej wiersz od sprzedawcy i naciśnij **Sprawdź i połącz**.
3. Na stronie [Szybkość i czystość](../vpn/speed-and-cleanliness.md) sprawdź kraj, szybkość i listy, na których widnieje ten adres.
4. Otwórz potrzebną stronę. Działa przez dzień lub dwa? Wtedy kup więcej.

Nie działa? Od razu napisz do sprzedawcy. Na zwrot często masz tylko dzień lub dwa.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
