---
layout: guide
lang: pl
title: "Domowy internet w podróży"
description: "Domowy internet w podróży. IPv4 przechodzi przez dom. IPv6 może wychodzić bezpośrednio. Ustaw w domu przekazywanie pakietów, NAT i DNS."
entrance: open
order: 34.3
---

# Domowy internet w podróży

[English](home-exit.md)

Gdy podróżujesz, możesz chcieć, aby strony widziały Twoje połączenie domowe zamiast hotelowego Wi-Fi. Poradnik [VPN dla całego domu](home-gateway.pl.md) opisuje urządzenia w Twojej sieci domowej. Ta strona opisuje sytuację, gdy wychodzisz z domu i kierujesz ruch laptopa lub telefonu z powrotem przez swój domowy komputer.

Wszystko jest tutaj domyślnie wyłączone. Włączasz to dopiero po sprawdzeniu podglądu i potwierdzeniu.

## W oknie aplikacji

Nie potrzebujesz tutaj poleceń, uprawnień administratora ani WireGuard. Aplikacja otwiera jeden port na routerze, daje każdemu z Twoich urządzeń własny kod i pokazuje, kto jest połączony.

Potrzebujesz domowego komputera, który pozostaje włączony i nie usypia się, oraz telefonu lub laptopa, które zabierasz w podróż. Zacznij w domu, przed wyjazdem.

1. Otwórz **Internet → Wszystkie sposoby i ustawienia → Dla zaawansowanych → Wyjście przez własny dom w podróży**.
2. Naciśnij **Sprawdź moją sieć domową**. Aplikacja pyta Twój router i serwer `stun.cloudflare.com` o adres Twojego domu. Sprawdzenie niczego nie otwiera. Jeśli włączony jest VPN dla całego komputera, najpierw go wyłącz.
3. Jeśli z Twoim domem można się połączyć z zewnątrz, nazwij urządzenie i naciśnij **Zobacz, co się zmieni**. Aplikacja pokaże porty. Następnie naciśnij **Włącz**.
4. Pojawi się kod QR. Na telefonie zeskanuj go w Workbench VPN albo w innej aplikacji VPN obsługującej VLESS. Dla laptopa naciśnij **Kopiuj zaproszenie** i dodaj je w Proxy Workbench jako własny klucz.
5. Wypróbuj to przed wyjazdem: wyłącz Wi-Fi w telefonie i połącz się przez internet mobilny. W oknie pojawi się wtedy komunikat „Sprawdzone z zewnątrz”.

Dla każdego kolejnego urządzenia naciśnij **Dodaj urządzenie**. Twoje własne urządzenia nie mają limitu ruchu ani czasu. Jeden kod działa jednocześnie maksymalnie z dwóch adresów.

Lista pokazuje, które urządzenia są online, kiedy ostatnio się łączyły i ile danych przesłały. Aplikacja nie pokazuje ani nie zapisuje odwiedzanych stron. Jeśli zgubisz telefon, naciśnij obok niego **Usuń**, a jego kod od razu przestanie działać. **Wyłącz** rozłącza wszystkie urządzenia i zamyka port na routerze. Kody zostają zachowane na następny raz.

Zaznacz **Włączaj automatycznie przy starcie**, jeśli obawiasz się przerwy w dostawie prądu. Po ponownym uruchomieniu aplikacja poczeka na sieć i router i sama otworzy dostęp ponownie. Sama aplikacja musi uruchamiać się razem z komputerem — włączysz to w jej ustawieniach.

### Co widzą inni

- Strony widzą Twój domowy adres. Wszystko, co robią Twoje urządzenia, wygląda tak, jakby było robione z domu.
- Twoje urządzenia nie mają dostępu do sieci domowej, routera ani tego komputera. Port pocztowy 25 jest zamknięty.
- Ruch przechodzi przez Twojego domowego dostawcę dwa razy: najpierw do domu, potem do strony. Ograniczeniem jest prędkość wysyłania Twojego domowego internetu.

### Gdy nie można połączyć się z domem

| Odpowiedź sprawdzenia | Co to oznacza | Co zrobić |
| --- | --- | --- |
| Router nie otwiera portów sam | UPnP i NAT-PMP są wyłączone w routerze | Włącz jedną z tych opcji i sprawdź ponownie. Możesz też otworzyć port ręcznie, jak opisano poniżej |
| Wiele domów pod jednym adresem (CGNAT) | Dostawca nie dał Ci własnego adresu IPv4 | Poproś dostawcę o publiczny adres IPv4 |
| Podwójny NAT | Twój router stoi za drugim routerem lub modemem dostawcy | Przełącz zewnętrzne urządzenie w tryb mostu albo otwórz port na obu |
| Tylko sieci z IPv6 | Z domem nie można się połączyć przez IPv4, ale przez IPv6 można | Włącz tę opcję. Sieci bez IPv6, jak w wielu hotelach, nie połączą się |

Aby otworzyć port ręcznie, znajdź w ustawieniach routera opcję przekierowania portów („Port forwarding”). Wpisz numer portu i adres komputera podane przez aplikację, dla TCP i UDP. Numer portu jest taki sam na zewnątrz i wewnątrz. Następnie zaznacz w oknie „Port na routerze został otwarty ręcznie”. Na tej samej stronie routera porównaj adres internetowy (WAN) z adresem pokazanym w oknie. Jeśli się różnią, Twój dom jest za adresem dostawcy i otwarcie portu nie pomoże.

Jeśli nie możesz zmienić sieci, działają dwa inne sposoby. [Tailscale](#sposób-2-węzeł-wyjściowy-tailscale) sam przechodzi przez takie sieci. [Własny serwer](buy-own-vpn.pl.md) nie zależy od Twojego domowego internetu, ale strony widzą adres serwera zamiast domowego.

### Gdy zmienia się adres Twojego domu

Dostawca może nadać Twojemu domowi inny adres. Stare kody przestaną wtedy działać, a urządzenie na liście poprosi o nowy kod. Trudno to zrobić w podróży, więc ustaw wcześniej nazwę, która podąża za adresem (DDNS) — wiele routerów ma tę funkcję. Wpisz tę nazwę w polu **Nazwa domu w internecie (DDNS), jeśli jest**, zanim włączysz wyjście.

## Sposób 1: polecenia dla WireGuard

Połączenie domowego komputera możesz udostępnić sobie w podróży na dwa wbudowane sposoby:

Urządzenie podróżne wysyła ruch IPv4 przez Twój domowy komputer. Najpierw ustaw w domu przekazywanie pakietów, NAT i DNS. IPv6 może nadal wychodzić bezpośrednio. Wyłącz tunel, aby wrócić do zwykłej sieci.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

Zostaw domowy komputer włączony i nie pozwól mu się uśpić. Zastąp HOST adresem WireGuard dostępnym z zewnątrz. Przy CGNAT może być potrzebny gotowy serwer pośredniczący (`--relay HOST:PORT` zamiast `--endpoint`). Podgląd sprawdza dane wejściowe bez otwierania portów i bez testowania dostępności. Bez podanego adresu domyślnie używany jest adres lokalny tego komputera.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
```

## 2. CODE → WireGuard

Na tym samym komputerze domowym i z tym samym folderem danych w ciągu dwóch minut zastąp CODE kodem potwierdzenia z podglądu. Uruchom oba polecenia po kolei. Gdy drugie polecenie czeka na dane, wklej jednorazowe zaproszenie. Domyślnie wygasa ono po 15 minutach.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Prześlij prywatnie tylko wynikowy profil klienta na drugie urządzenie i zaimportuj go w WireGuard. Profil hosta z następnego polecenia zostaw na komputerze domowym. Zastosuj go tam i przed połączeniem ogranicz dostęp za pomocą zapory. Polecenia przygotowują pliki. WireGuard, routing i ograniczenia portów wymagają osobnej konfiguracji. To bezpośrednie połączenie działa poza bieżącym VPN. Nie włączaj go, jeśli koliduje z Twoją ochroną.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Wyłącz tunel, sprawdź identyfikator i zastąp PEER_ID. Po cofnięciu lub wygaśnięciu dostępu zastosuj zaktualizowany profil hosta albo usuń urządzenie w WireGuard. Wcześniej zaimportowana kopia pozostaje aktywna do czasu aktualizacji.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

## Sposób 2: węzeł wyjściowy Tailscale

Jeśli już korzystasz z Tailscale na swoich urządzeniach, sam poradzi sobie z przekraczaniem NAT bez zmian w routerze:

1. Zainstaluj Tailscale na domowym komputerze i zaloguj się na swoje prywatne konto.
2. W ustawieniach Tailscale na domowym komputerze włącz **Advertise exit node** (w systemie Linux: `tailscale set --advertise-exit-node`).
3. Zatwierdź domowy komputer jako węzeł wyjściowy w konsoli administracyjnej Tailscale. Zostaw go jako prywatny i bez tagów, jeśli chcesz, aby zarządzał nim Workbench w systemie Linux.
4. Na urządzeniu podróżnym:
   - **Linux z Proxy Workbench:** postępuj zgodnie z instrukcją [Użyj osobistego węzła wyjściowego Tailscale](../gateway/tailnet-exit.md) albo uruchom `proxy-workbench tailnet-exit list`, następnie `preview`, a potem `apply --confirm`. W aplikacji na komputer możesz też otworzyć **Brama → Wyjście domowe przez Tailscale**.
   - **Windows, macOS, Android, iPhone:** otwórz aplikację Tailscale, wybierz **Exit Node** i wskaż swój domowy komputer.
5. Gdy skończysz, wyłącz węzeł wyjściowy w Tailscale (albo uruchom `proxy-workbench tailnet-exit clear --node <NODE_ID> --confirm` w systemie Linux).

[VPN dla całego domu: konsola, telewizor, iPhone](home-gateway.pl.md) · [Skonfiguruj własny serwer](own-server.pl.md)

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
