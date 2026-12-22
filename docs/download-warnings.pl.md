# Jeśli system ostrzega przed pobranym plikiem

*Polski · [Oryginał w języku angielskim](download-warnings.md#if-your-system-warns-about-a-download). W razie rozbieżności obowiązuje wersja angielska.*

**Zatrzymaj się i nie otwieraj pliku.** Nie wyłączaj zabezpieczeń. Jeśli system przeniósł plik do kwarantanny lub go usunął, nie cofaj tej decyzji. Zapisz nazwę alertu, nazwę pliku, wersję i link do wydania. Samo ostrzeżenie nie dowodzi, że to fałszywy alarm.

Instalatory 3.3.3, 3.3.2, 3.3.1, 3.3.0, 3.2.0 i 3.1.0 nie mają podpisu wydawcy. Dla wersji 3.2.0 użyj [osobnej listy obejmującej wszystkie 12 plików](checksums-v3.2.0.txt), w tym `SHA256SUMS`. [Polecenie weryfikujące](signing.md#release-320) działa offline. Do ręcznego sprawdzenia zdobądź SHA-256 z zaufanego źródła dla tej samej wersji i architektury. W wydaniach zawierających sumy kontrolne poszukaj odpowiedniej nazwy pliku dla Windows z dopisanym `.sha256` albo dokładnej nazwy obrazu dysku w `SHA256SUMS-macos-arm64` lub `SHA256SUMS-macos-x86_64`. Jeśli nie ma pasującego wpisu, nie otwieraj pliku.

W folderze z pobranym plikiem zastąp `FILE` dokładną nazwą pliku i uruchom polecenie dla swojego systemu. Porównaj wszystkie 64 znaki, nie zwracając uwagi na wielkość liter.

- Windows PowerShell · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`
- Terminal w macOS · `shasum -a 256 'FILE'`

Sprawdź [stronę wydań projektu](https://github.com/DavidVoitenko/proxy-workbench/releases), wersję, platformę i architekturę. W przypadku podpisanych plików sprawdź wydawcę w szczegółach podpisu cyfrowego. Jeśli wydanie zawiera poświadczenie kompilacji, [zweryfikuj pochodzenie kompilacji](signing.md#verify-the-build-origin), porównując je z oczekiwanym repozytorium i commitem.

Jeśli skrót się różni, pochodzenie jest niepewne albo ostrzeżenie nie znika, przerwij instalację. Przekaż treść ostrzeżenia i szczegóły wydania swojemu zespołowi ds. bezpieczeństwa. Nie udostępniaj pliku, danych osobowych ani kluczy.

## Sprawdzanie wydania przez GitHub

Wydania 3.1.0 i 3.2.0 nie mają pełnego zestawu poświadczeń. W przypadku wydań z poświadczeniami i wspólnym plikiem `SHA256SUMS` pobierz ten plik razem z wybranym plikiem wydania. Użyj osobnej, zaufanej instalacji Proxy Workbench z poleceniem `verify-release` oraz uwierzytelnionego GitHub CLI (`gh`). Zastąp `vVERSION` dokładnym tagiem, a `FILE` ścieżką do pobranego pliku. Do pełnego sprawdzenia użyj osobnego katalogu `DIR` ze wszystkimi załącznikami, łącznie z manifestami i listami sum kontrolnych. Pomiń dwa automatyczne linki GitHuba „Source code”.

```sh
proxy-workbench verify-release vVERSION FILE
proxy-workbench verify-release vVERSION --all DIR
```

Polecenie używa `gh`, aby pobrać metadane tagu i plików oraz wyszukać poświadczenia według skrótu. Zawartość plików pozostaje na Twoim komputerze. Dodaj `--commit` i wszystkie 40 znaków niezależnie sprawdzonego commita, aby wymusić zgodność właśnie z nim. Powodzenie potwierdza, że sprawdzone bajty pochodzą z procesu wydawniczego projektu. [Podpis wydawcy sprawdź osobno](signing.md). Zatrzymaj się przy każdym błędzie, także gdy plik mógł zostać ponownie przesłany ręcznie. Wydanie 3.1.0 nie ma takiego dowodu.

## Sprawdzanie SHA-256 offline

Dla wersji 3.1.0 użyj [pełnej listy](checksums-v3.1.0.txt) i postępuj według [instrukcji dla pojedynczego pliku lub całego folderu](signing.md#release-310). Listę sporządzono już po wydaniu. Nie zastępuje ona podpisu wydawcy ani poświadczenia kompilacji.

Do automatycznego porównania użyj osobnej, zaufanej kopii repozytorium projektu i Pythona 3.11 lub nowszego. Uruchom polecenia z katalogu głównego projektu, a przykładowe nazwy plików zawierające `VERSION` zastąp rzeczywistymi.

Jeśli sprawdzasz jeden pobrany plik, umieść obok niego odpowiadający mu plik `.sha256`. Możesz też podać jako drugi argument wspólny plik `SHA256SUMS` albo listę sum kontrolnych dla właściwej architektury macOS.

```sh
python packaging/check_download.py proxy-workbench-VERSION-windows-x64-setup.exe
python packaging/check_download.py proxy-workbench-VERSION-macos-arm64.dmg SHA256SUMS-macos-arm64 --json
```

Skrypt sprawdzający odczytuje pliki lokalne, nie uruchamia pobranego pliku i nie wysyła danych. Wymaga dokładnie jednego wpisu o identycznej nazwie pliku, z uwzględnieniem wielkości liter. Kod wyjścia 0 oznacza zgodność sumy kontrolnej, 1 niezgodność lub nieukończone sprawdzenie, a 2 nieprawidłową składnię polecenia.

**Zgodność SHA-256 nie dowodzi bezpieczeństwa ani autorstwa.** Atakujący, który podmienił zarówno plik, jak i sumę kontrolną, mógłby doprowadzić do zgodności. Ten wynik nigdy nie oznacza zgody na uruchomienie pliku.

Tylko po angielsku: [JSON i format sum kontrolnych](download-warnings.md#json-and-checksum-format) · [raporty przed wydaniem, dla opiekunów projektu](download-warnings.md#review-existing-reports-before-a-release)
