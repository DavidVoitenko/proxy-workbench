---
layout: guide
lang: pl
title: "Rozszerzenie do przeglądarki z jednym przyciskiem"
description: "Załaduj rozszerzenie w Chrome, Edge, Brave, Operze lub Firefoxie, aby kierować przez sprawdzone darmowe proxy, własne proxy albo lokalną bramę tylko ruch tej przeglądarki."
entrance: open
order: 12
---

# Rozszerzenie do przeglądarki z jednym przyciskiem

[English](extension.md)

Rozszerzenie jest przeznaczone do komputera, na którym nie można niczego instalować. Zmienia adres tylko w tej przeglądarce i nie wymaga uprawnień administratora.

**Potrzebny przycisk: Połącz**

## Pobierz archiwum

- Dla Chrome, Edge, Brave i Opery: [proxy-workbench-extension-chrome.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-chrome.zip)
- Dla wersji Firefox 109 i nowszych, w tym Firefox 115 ESR, pobierz [proxy-workbench-extension-firefox.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-firefox.zip).

W sklepach przeglądarek nie ma jeszcze rozszerzenia, więc wczytaj je ręcznie. Nie potrzebujesz Pythona ani żadnego innego programu. Jeśli pobieranie się nie zaczyna, pobierz te same pliki [z GitHuba](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension).

## Instalacja w Chrome, Edge, Brave i Operze

1. Rozpakuj archiwum do folderu, który zostanie na swoim miejscu, na przykład w Dokumentach. Przeglądarka czyta rozszerzenie z tego folderu, więc go nie usuwaj ani nie przenoś.
2. Otwórz stronę rozszerzeń: `chrome://extensions`, `edge://extensions`, `brave://extensions` lub `opera://extensions`.
3. Włącz **Tryb programisty**.
4. Kliknij **Załaduj rozpakowane** i wybierz folder zawierający `manifest.json`.
5. Przypnij Proxy Workbench do paska narzędzi.

Nowa wersja nie pojawi się sama. Pobierz archiwum ponownie, zastąp pliki w tym samym folderze i kliknij okrągłą strzałkę na karcie rozszerzenia.

### Inne przeglądarki na komputerze

| Przeglądarka | Czego potrzebujesz |
| --- | --- |
| Edge | Archiwum Chrome, tryb programisty na `edge://extensions`. |
| Opera | Archiwum Chrome, `opera://extensions`. Sprawdź dostęp do potrzebnych stron. Wbudowany VPN lub narzędzia proxy mogą blokować sterowanie proxy. |
| Brave | Archiwum Chrome, `brave://extensions`. Sprawdź, które rozszerzenie steruje proxy. |
| Yandex Browser | Wypróbuj archiwum Chrome na `browser://extensions`, jeśli dostępna jest opcja ładowania folderu. |
| Vivaldi | Archiwum Chrome, `vivaldi://extensions`. |
| Safari | Żadne z archiwów nie pasuje. Safari wymaga osobnej wersji z innym sposobem sterowania siecią i podpisu Apple. |

Odmiany Chrome wymagają obsługi Manifest V3 i uprawnienia do sterowania proxy. Logowanie hasłem wymaga Chrome 108 albo zgodnej przeglądarki z `webRequestAuthProvider`. Zostaw włączone zabezpieczenia przeglądarki i administratora, jeśli blokują tę funkcję.

## Instalacja w Firefoxie

To samo archiwum obsługuje Firefox 115 ESR na Windows 7, 8 i 8.1 oraz starszych Macach. Przy instalacji Firefox nadaje dostęp do wszystkich stron, aby rozszerzenie mogło kierować żądania. Nie musisz włączać dostępu dla każdej strony osobno. Proxy pozostaje wyłączone, dopóki nie klikniesz **Połącz**.

1. Rozpakuj archiwum do folderu.
2. Otwórz `about:debugging#/runtime/this-firefox`.
3. Kliknij **Wczytaj tymczasowy dodatek** i wybierz plik `manifest.json` z tego folderu.

Firefox przechowuje dodatek wczytany w ten sposób tylko do zamknięcia przeglądarki. Po każdym uruchomieniu ponownie wczytaj `manifest.json`. Tak będzie, dopóki rozszerzenie nie trafi do sklepu.

Aby zaktualizować dodatek, rozłącz się, zastąp pliki w tym samym folderze i kliknij **Odśwież** na karcie rozszerzenia na stronie `about:debugging#/runtime/this-firefox`. Zachowaj ten sam profil przeglądarki i nie usuwaj dodatku, aby nie stracić ustawień ani list stron.

## Jak korzystać

1. Kliknij ikonę rozszerzenia i wybierz źródło:
   - **Darmowe sprawdzone**: proxy HTTP i SOCKS5 sprawdzane co trzy godziny przez GitHub Actions tego projektu, z zapasowymi kopiami.
   - **Moje proxy**: host, port oraz opcjonalnie nazwa użytkownika i hasło. W przypadku proxy wymagającego logowania kliknij **Zezwól na logowanie do proxy**.
   - **Lokalna brama**: Proxy Workbench uruchomiony na tym komputerze (domyślnie `127.0.0.1:8899`).
2. W przypadku darmowych proxy wybierz **Kraj** (domyślnie **Najszybszy**) i kliknij **Połącz**.
3. Przed pierwszym połączeniem przez darmowe proxy rozszerzenie wyświetli ostrzeżenie. Przeczytaj je i kliknij **Rozumiem, połącz**.
4. Rozszerzenie sprawdza kandydatów po kolei, maksymalnie 12 adresów, każdy z limitem 6 s, i pokazuje postęp: **Sprawdzanie proxy 3 z 12**.
5. Gdy plakietka pokaże **ON**, otwórz stronę. Po zakończeniu kliknij **Rozłącz**.

## Które strony korzystają z proxy

Domyślnie wybrane są **Wszystkie strony**. Localhost, adresy prywatne i wpisy w polu **Pomijaj proxy** łączą się bezpośrednio. Reguły domen obejmują subdomeny.

**Gdy wybierzesz stronę, listę lub kartę, reszta ruchu idzie bezpośrednio bez ochrony tego proxy.** Obrazy i filmy mogą korzystać z innych domen. Test połączenia nadal używa proxy. W Chrome obejmuje to wszystkie żądania HTTPS do `www.gstatic.com`, ponieważ przeglądarka ukrywa ścieżkę strony.

1. Otwórz zwykłą stronę i kliknij ikonę rozszerzenia. Wybierz **Tylko ta strona**, aby kierować pokazaną domenę we wszystkich kartach. W Chrome uprawnienie `activeTab` pozwala rozszerzeniu odczytać adres bieżącej strony po otwarciu okna rozszerzenia.
2. W Firefoxie **Tylko ta karta** podąża za przejściami w tej karcie. Pozostałe karty i żądania bez identyfikatora karty łączą się bezpośrednio.
3. Sprawdź wybór, kliknij **Połącz** i odśwież stronę. Kliknij wybór ponownie przed połączeniem, aby go anulować. **Rozłącz** przywraca poprzednie ustawienia przeglądarki. Zamknięcie wybranej karty również rozłącza proxy.
4. Dla zapisanej listy otwórz **Ustawienia → Tylko wskazane strony**. Wybierz **Wideo**, **AI**, **Społeczności** albo pojedyncze usługi. Dodaj własne domeny po jednej w wierszu i kliknij **Zapisz**. Zmiany zadziałają przy następnym połączeniu. Aby wrócić do zwykłego trybu, wybierz **Wszystkie strony** i sprawdź wyjątki.

## Wybierz kraj dla strony lub karty

W sekcji **Darmowe sprawdzone** kliknij **Odśwież listę**. Menu **Kraj** pokazuje dwuliterowe kody obok nazw. Kraj pochodzi z ostatniego sprawdzenia listy; adres wyjściowy mógł się od tego czasu zmienić.

1. Otwórz **Ustawienia → Kraj dla witryny**. Wpisz domenę, spację i kod kraju. Użyj jednego wiersza na domenę, maksymalnie 20 domen.
2. Kliknij **Zapisz**. Reguły zadziałają przy następnym połączeniu i obejmują subdomeny. Bardziej szczegółowa subdomena ma pierwszeństwo. **Pomijaj proxy** ma pierwszeństwo przed obiema regułami.
3. W trybie **Tylko wskazane strony** domeny z przypisanym krajem również korzystają z proxy. **Tylko ta strona** i **Tylko ta karta** używają głównego wyboru kraju. Aby usunąć regułę, skasuj jej wiersz i zapisz.
4. Chrome i Edge stosują regułę domeny we wszystkich kartach. W Firefoxie połącz się w trybie **Wszystkie strony**, otwórz kartę i kliknij ikonę rozszerzenia. Wybierz **Kraj dla tej karty** i odśwież stronę. Możesz użyć różnych krajów dla tej samej strony w dwóch kartach.

W Firefoxie plakietka pokazuje kod kraju wybrany dla karty. Żądania z tym identyfikatorem karty używają jej kraju przed dowolną regułą witryny. Wyjątki nadal obowiązują. Żądania bez identyfikatora karty stosują ogólne reguły. Wybierz **Użyj ustawień witryny i przeglądarki**, aby cofnąć zmianę. Zamknięcie karty lub rozłączenie również usuwa wybór. Możesz ustawić kraj dla maksymalnie 20 kart naraz.

Przeglądarka otrzymuje do czterech adresów z tego samego kraju dla strony lub karty. Jeśli przestaną działać, strona może przestać się wczytywać. Rozszerzenie nie przełącza tej reguły na połączenie bezpośrednie ani inny kraj. Jeśli dla nowego wyboru karty nie ma adresów, rozszerzenie zgłosi problem i zachowa poprzedni wybór.

## Użyj bramy aplikacji na komputerze

Jeśli brama HTTP działa już w Proxy Workbench, wybierz **Lokalna brama**, sprawdź zgodność adresu i portu z aplikacją na komputerze i kliknij **Połącz** w rozszerzeniu. Rozszerzenie samo nie wyszukuje aplikacji ani jej nie uruchamia. Punkt wyjścia zmienisz w ustawieniach bramy. Kliknij **Rozłącz**, aby przywrócić ustawienia przeglądarki.

## Przenieś reguły ze SwitchyOmega lub ZeroOmega

1. W starym rozszerzeniu wybierz „Import/Export -> Make backup”. Zachowaj ten plik tylko dla siebie.
2. W Proxy Workbench wybierz **Ustawienia → Importuj reguły** i wskaż plik `.bak` (schemat 2 JSON) albo listę AutoProxy w UTF-8 lub Base64. Limity to 1 MiB, 256 profili i 4096 reguł razem z istniejącą listą.
3. Sprawdź proponowany tryb, domeny dla proxy i wyjątki. Pominięte wpisy pokazują numery wierszy albo numery profili i reguł, na przykład `#2/3`. Obsługiwane są proste domeny, w tym `*.example.org`, `||example.org^` i wyjątki takie jak `@@||example.org^`. Domeny z różnych profili korzystają z jednego wybranego proxy. Ścieżki, złożone wzorce, serwery, hasła, subskrypcje i skrypty nie są importowane.
4. Kliknij **Dodaj do listy**, sprawdź pola i kliknij **Zapisz**. Dodanie domen dla proxy wybiera tryb **Tylko wskazane strony**. Istniejące wpisy zostają na miejscu. **Anuluj** w podglądzie zostawia wszystko bez zmian. Po zapisaniu usuń dodane wiersze i przywróć poprzedni tryb, aby cofnąć zmianę.

## Użyj proxy Workbench w Omega

Najpierw zrób kopię zapasową w Omega. W aplikacji na komputerze sprawdź adres i port działającej bramy HTTP. W SwitchyOmega lub ZeroOmega utwórz profil „Proxy”, wpisz HTTP, `127.0.0.1` i ten port, zastosuj zmiany i wybierz profil. Tylko jedno rozszerzenie powinno sterować proxy.

Dla ZeroOmega możesz [pobrać profil bramy](../gateway/omega-profile.md#download-from-desktop) w „Brama -> Narzędzia dla programistów -> ZeroOmega”. Wybierz zachowanie obecnych ustawień, sprawdź zmiany i wczytaj nowy plik przez „Import/Export -> Restore from file”. Przywracanie zastępuje ustawienia. Aby wrócić, przywróć pierwotną kopię i wybierz poprzedni profil.

## Hasła proxy w Chrome

W sekcji **Moje proxy** wybierz HTTP i wpisz adres, port, nazwę użytkownika oraz hasło. Kliknij **Zezwól na logowanie do proxy**. Dostęp do wszystkich stron pozwala przeglądarce zgłaszać prośby o logowanie do proxy dla dowolnego celu. Rozszerzenie odpowiada tylko wybranemu serwerowi i portowi, raz na żądanie. W razie odrzucenia sprawdź dane. Chrome nie obsługuje tej metody logowania dla SOCKS5.

Profil przeglądarki zapisuje te dane. Aby trzymać hasło w aplikacji na komputerze, użyj opcji **Lokalna brama** z prywatnym lokalnym portem niewymagającym hasła. Trzymaj ten port zamknięty dla innych urządzeń.

## Co widzą strony

Otwórz **Co widzą strony**, aby sprawdzić strefę czasową i języki przeglądarki. Rozszerzenie ich nie zmienia. **Sprawdź IP i WebRTC** łączy się z `api64.ipify.org`. Usługa widzi IP żądania ze strony rozszerzenia. W trybie strony, listy lub karty to żądanie może iść bezpośrednio, więc wybrana strona może pokazywać inny adres.

Sprawdzenie WebRTC szuka lokalnych adresów bez zewnętrznego serwera. Przeglądarka może pokazać nazwę `.local` albo ukryć adresy. Pusty wynik nie gwarantuje ochrony. **Ogranicz WebRTC podczas połączenia** steruje ustawieniem przeglądarki dla wszystkich kart. Odznacz pole wyboru, aby usunąć ograniczenie rozszerzenia.

Firefox oferuje też opcję **Wyłącz WebRTC na czas połączenia. Rozmowy mogą zostać przerwane.** Dotyczy ona wszystkich kart, w tym wyjątków. Domyślnie jest odznaczona. Odznacz ją lub rozłącz się, aby przywrócić poprzednie ustawienie. Chrome i Edge pozwalają rozszerzeniu ograniczyć ruch WebRTC przez UDP.

Jeśli Twoja przeglądarka nie obsługuje sterowania WebRTC, rozszerzenie zastępuje to pole wyboru krótkim wyjaśnieniem.

## Warto wiedzieć

- **Tylko ta przeglądarka.** Rozszerzenie nie zmienia ustawień całego komputera i nie jest systemowym VPN. Pozostałe programy łączą się bezpośrednio.
- **Serwery innych osób.** Darmowe proxy należą do innych osób. Właściciel widzi, jakie strony otwierasz. Nie wpisuj przez nie haseł ani nie otwieraj banku.
- **Tylko HTTPS.** Przez darmowe proxy przechodzą wyłącznie adresy `https://` i `wss://`. Strony `http://` dla wybranych witryn są blokowane.
- **WebRTC.** Przy zaznaczonym polu wyboru rozszerzenie ustawia `webRTCIPHandlingPolicy` na `disable_non_proxied_udp`, jeśli pozwala na to przeglądarka. Jeśli polityka przeglądarki blokuje to ustawienie, WebRTC nadal może ujawnić Twój prawdziwy adres.
- **Etykiety krajów.** Kraje pochodzą z pliku `proxies/countries.json` albo z etykiet przy pojedynczych adresach. Same liczby proxy dla krajów nie pozwalają wskazać serwera z wybranego kraju.
- **Lokalne przechowywanie.** Ustawienia i reguły zostają w przeglądarce. Listy i sprawdzenia korzystają z usług zewnętrznych.

## Jeśli się nie udało

- **Nie można włączyć trybu programisty.** Osoba zarządzająca tym komputerem zablokowała tę opcję i nie da się tam wczytać rozszerzenia.
- **Nie znaleziono działającego proxy.** Rozszerzenie sprawdziło maksymalnie 12 adresów i wyłączyło proxy. Spróbuj wybrać inny kraj, kliknij **Odśwież listę** albo ponów próbę później.
- **Nie można wczytać listy proxy z GitHub ani jego kopii.** Ta sieć blokuje GitHub i jego kopie. Użyj **Moje proxy** albo **Lokalna brama**.
- **Proxy przestało działać podczas używania.** Rozszerzenie szuka zastępczego darmowego proxy. Plakietka pokazuje `...` podczas wyszukiwania, `ON` po połączeniu i `X`, jeśli nie udało się nawiązać pierwszego połączenia. Jeśli żaden zamiennik nie działa, `STOP` oznacza, że ruch przez główne proxy jest wstrzymany. Rozszerzenie ponawia próbę co minutę. Reguły krajów i wyjątki nadal obowiązują. Kliknij **Rozłącz**, aby przywrócić ustawienia przeglądarki. Własne proxy i lokalna brama nigdy nie przełączają się na serwer innej osoby.
- **Bank albo lokalna strona nie działa.** Dodaj jej domenę do **Pomijaj proxy** i kliknij **Zapisz**.
- **Własne proxy z hasłem nie działa.** Sprawdź nazwę użytkownika i hasło, a następnie kliknij **Zezwól na logowanie do proxy**.
- **Potrzebujesz VPN dla całego komputera.** Użyj aplikacji Proxy Workbench na komputerze: [Otwórz zablokowane strony jednym przyciskiem](connect.pl.md).

## Zbuduj samodzielnie

Archiwa są tworzone z folderu [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser). Jeśli chcesz zbudować je samodzielnie, pobierz kod źródłowy i uruchom to polecenie z użyciem wersji Python 3.11 lub nowszej. Jeśli w archiwum brakuje nowych przycisków, zbuduj rozszerzenie z bieżących źródeł.

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
