# Ręczny wybór osobistych wyjść

*Polski · [Oryginał w języku angielskim](vpn-personal.md). W razie rozbieżności obowiązuje wersja angielska.*

`vpn_personal.PersonalPool` łączy jeden otwarty [panel osobisty](personal.md) z [modelem prywatnych wyjść](vpn-foundation.md). Działa wyłącznie z zapisanymi testami osobistymi. Nie importuje wyników publicznych, nie odpytuje punktów końcowych, nie uruchamia procesów i nie zmienia ustawień systemu.

## Od importu do prywatnej konfiguracji

1. Otwórz **Źródła → Dodaj moje serwery proxy**. Wklej wiersze z czterema polami `ip:port:user:pass`, adresy URL proxy, wiadomość od dostawcy z opisanymi polami albo obsługiwany dokument JSON. Nagłówki tabel oraz formaty Proxy-Cheap i Proxy-Seller opisuje [importer osobisty](personal-import.md). Wiersz z czterema polami jest domyślnie traktowany jako HTTP. W adresie URL zakoduj dosłowny znak `@` w haśle jako `%40`. W polu JSON lub w wiadomości z opisanymi polami `%40` pozostaje trzema znakami.
2. Sprawdź liczniki i odrzucone wiersze. Wybierz miejsce przechowywania i potwierdź import. Dwa loginy na tym samym hoście i porcie to osobne konta. Rozróżnisz je po identyfikatorze dostępu i rewizji. Lista **Moje serwery proxy** pokazuje adresy. Okno wyboru VPN i raport o formacie pomijają hosty, nazwy użytkowników i hasła.
3. W sekcji **Moje serwery proxy** sprawdź wybrane konta względem celu, z którego masz prawo korzystać. Ten krok wykonuje żądania sieciowe. Sam import nie daje dostępu do puli VPN.
4. W [podglądzie VPN](vpn-preview.ru.md) wybierz kwalifikujące się konta i potwierdź, że należą do Ciebie. Sprawdź konfigurację za pomocą rdzenia w przypiętej wersji albo zapoznaj się ze [zgodnością eksportu na urządzenia](vpn-devices.md). Konfiguracja i prywatny plik dostawcy zawierają dane logowania. Eksport na urządzenia domyślnie je pomija, a ich dołączenie wymaga osobnego potwierdzenia. Chroń pliki zawierające hasła. Eksport profilu nie włącza tunelu na komputerze.

W przypadku zwykłego JSON-a podaj tablicę rekordów albo umieść ją pod jedynym kluczem najwyższego poziomu `proxies`. Każdy rekord wymaga pól `protocol`, `host` i `port`. Do uwierzytelniania podaj zarówno `username`, jak i `password` albo pomiń oba. Obsługiwane protokoły to `http`, `https`, `socks5` i `socks5h`. Dodatkowe pola, niepełne dane logowania i sprzeczne hasła dla tego samego dostępu powodują odrzucenie całego dokumentu. Te fikcyjne przykłady pokazują strukturę danych wejściowych.

```json
{
  "proxies": [
    {"protocol":"http","host":"edge.invalid","port":8080,"username":"demo-one","password":"example-1"},
    {"protocol":"socks5h","host":"relay.invalid","port":1080,"username":"demo-two","password":"example-2"}
  ]
}
```

## Sprawdzanie pierwotnych wyjść subskrypcji

**Wersja 3.2.0.** Otwórz **Źródła → Konfiguracja VPN** i wybierz **Odśwież**. Pod każdą aktywną subskrypcją zobacz, kiedy wygasa jej najstarszy kwalifikujący się test albo ile wyjść jest niedostępnych. Urządzenie może zażądać krótszej listy, ale gdy serwer sprawdza uprawnienie, warunki nadal musi spełniać każdy pierwotny wpis. [Timer aktualizacji klienta na Androida](vpn-subscription.md#refresh-a-remote-profile-in-sing-box-for-android) nie uruchamia testów w aplikacji Desktop. Przedłużenie czasu życia subskrypcji nie przedłuża ważności pomiaru.

1. Wybierz **Sprawdź pierwotne wyjścia** obok identyfikatora urządzenia. Workbench ponownie odczytuje bieżące uprawnienie, sprawdza identyfikatory, miejsce przechowywania i rewizje w sekcji **Moje serwery proxy** i wstępnie zaznacza tylko te wpisy. Nie wysyła żadnego żądania do proxy ani do usługi zewnętrznej.
2. Sprawdź cel i wybierz **Sprawdź wybrane**. Zwykły test ręczny używa wybranego przez Ciebie celu i limitu ruchu. Uruchamiaj go tylko dla usługi, którą kontrolujesz. Zmiana rewizji anuluje żądanie.
3. Po teście odśwież sekcję **Konfiguracja VPN** i odczytaj nowy termin wygaśnięcia. Jeśli wpis został usunięty, zablokowany lub zastąpiony albo jest w użyciu, rozwiąż ten problem przed ponownym sprawdzeniem. Aplikacja nie podstawia innego wpisu. Cofnięte uprawnienie trzeba wydać od nowa.

Uwierzytelniona odpowiedź `status` z `POST /api/personal/vpn-preview` zawiera `exit_checks` dla obsługiwanych uprawnień. `unavailable` podaje liczbę pierwotnych rewizji dostępu, których brakuje na liście kwalifikujących się wpisów. Gdy wynosi zero, `earliest_expiry` to najwcześniejszy termin ważności testu w sekundach czasu Unix. W przeciwnym razie termin ma wartość null. Obecny limit wieku testu to 15 minut. To stan z danej chwili. Przy każdym dostarczeniu konfiguracji nadal obowiązuje kontrola terminu ważności, limitu, danych logowania, zasad i połączenia. Ponowny test wpisu nigdy nie odnawia uprawnienia ani nie dowodzi, że urządzenie zaimportowało zaktualizowany plik.

## Śledzenie terminów ważności testów

Otwórz **Źródła → Konfiguracja VPN → Śledź terminy ważności testów** obok jednego aktywnego urządzenia. Desktop ponownie odczytuje stan lokalny, dopóki ta sekcja jest otwarta i widoczna. Zamknięcie sekcji, zmiana karty lub zamknięcie aplikacji Desktop kończy ten podgląd. Jego otwarcie ani zamknięcie nie uruchamia testów proxy i nie zmienia żadnego timera, zatwierdzenia ani czasu życia urządzenia. Po zmianie otwórz go ponownie, aby zobaczyć aktualny stan.

Lista zachowuje pierwotną kolejność z uprawnienia. Każdy wiersz identyfikuje wyjście końcówką identyfikatora i rewizją, pokazuje bieżący termin ważności testu, a potem wymienia pasujące timery osobiste z identyfikatorem, interwałem i następną próbą. Wcześniej zatwierdzony timer może obejmować tylko część wyjść tego urządzenia albo zawierać także inne wpisy. Każde wyjście jest liczone raz, jeśli co najmniej jeden timer może podjąć próbę **zanim** wygaśnie ten test i zanim skończy się uprawnienie urządzenia. Nie liczą się: timer wstrzymany lub zajęty, niezatwierdzona sieć, zmieniony profil, element pominięty przy częściowym ponowieniu ani próba już trwająca. Uwzględniane są opóźnienia usługi, przerwa wymagana przez profil i bieżące oczekiwanie harmonogramu. Brakujący lub niespełniający warunków test nie ma już pozostałego okna czasowego.

**Zwykłe timery zaczynają się od 15 minut. Udany test musi mieć mniej niż 15 minut.** Nowy zwykły timer nie może zapobiec pierwszej przerwie. Na przykład test z 10:00 wygasa o 10:15. Timer utworzony o 10:01 ma pierwszy termin najwcześniej o 10:16. Udany test ręczny o 10:06 może przesunąć termin ważności tego wyjścia na 10:21. Zaplanowany termin to tylko przewidywany moment startu. Inne zadania, oszczędzanie energii, limity ruchu lub nieudany test nadal mogą przerwać aktualizacje. Przed planowanym pobraniem sprawdź wszystkie pierwotne wyjścia.

### Tworzenie lub przywracanie pasującego harmonogramu

1. Dopóki wszystkie pierwotne testy spełniają warunki, wybierz **Przejrzyj harmonogramy w Moich proxy**. Aplikacja otworzy **Harmonogramy** dla tego urządzenia. Jeśli testy są niedostępne, najpierw użyj **Sprawdź pierwotne wyjścia**. Wpisy w magazynie systemowym zawsze wymagają testów ręcznych.
2. Przejrzyj istniejące timery. Aby dodać nowy, użyj profilu zapisanego w tym samym magazynie albo wybierz **Zapisz profil kontroli**, aby podać kontrolowany przez siebie cel i zapisać jego reguły. Ustaw interwał nie krótszy niż przerwa wymagana przez profil, a potem wybierz **Utwórz harmonogram**. Przed potwierdzeniem sprawdź cel, urządzenie, interwał i pierwotne rewizje. Ta akcja zawsze używa całej pierwotnej grupy z danego magazynu. Zmiana pól wyboru w tabeli nie ma na to wpływu. Gdy część wpisów pochodzi z sesji, a część z pliku, sprawdź każdy magazyn osobno.
3. Po ponownym uruchomieniu aplikacji Desktop odblokuj ten sam zaszyfrowany plik, sprawdź wpisy i wydaj nowy link dla urządzenia. Starego linku nie można odzyskać. W nowym przeglądzie urządzenia wybierz **Wznów** przy pasującym zapisanym planie. Można tu wznowić tylko zweryfikowany plan, który zawiera dokładnie te same wpisy z pliku. Sprawdź czas oczekiwania, oczekujące wpisy i to, czy potrzebne jest nowe zatwierdzenie sieci. Anulowanie pozostawia timer wyłączony. Timery sesji znikają po zamknięciu aplikacji.
4. Użyj **Usuń**, aby zatrzymać konkretny timer. Szerszymi planami i nieaktualnymi wyborami zarządzaj w zwykłej sekcji **Moje serwery proxy → Harmonogramy**. To niezależne [harmonogramy osobiste](personal-schedule.md). Cofnięcie lub wygaśnięcie linku urządzenia nie zatrzymuje zwykłych timerów. Zatrzymanie timera nigdy nie przedłuża dostępu urządzenia ani nie znosi oczekiwania narzuconego przez usługę.

Podczas zmiany harmonogramów możesz zostawić otwartą sekcję **Śledź terminy ważności testów**. Przed sprawdzeniem Twojego żądania Desktop chwilę czeka na zakończenie równoczesnego odczytu lokalnego. Potwierdzoną zmianę wysyła tylko raz. Jeśli Desktop pozostaje zajęty, przed potwierdzeniem kolejnej akcji otwórz ponownie **Harmonogramy** i zobacz, które zmiany weszły w życie. Jeśli zmienił się pierwotny wpis, sprawdź wpisy ponownie.

Endpoint właściciela w aplikacji Desktop używa `exit-schedules` do obserwacji lokalnej, `exit-schedule-review` do pasujących planów i `exit-schedule-start` do jednego potwierdzonego utworzenia lub wznowienia. Zanim przyjmie timer, ponownie sprawdza aktywne uprawnienie, rewizję dostarczania, tożsamość pierwotnych dostępów, miejsce przechowywania i reguły profilu. Nigdy nie używa adresu URL urządzenia do autoryzacji testu.

Tylko po angielsku: [ponowny test w czasie życia linku](vpn-personal.md#recheck-only-during-this-links-lifetime) · [integracja z Pythonem](vpn-personal.md#integration) · [kwalifikowanie i unieważnianie](vpn-personal.md#eligibility-and-invalidation) · [co potwierdzają testy](vpn-personal.md#what-the-checks-establish)
