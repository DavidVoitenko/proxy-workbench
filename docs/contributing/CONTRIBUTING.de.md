# Zu Proxy Workbench beitragen

[English](../../CONTRIBUTING.md) · [Русский](CONTRIBUTING.ru.md) · [Українська](CONTRIBUTING.uk.md) · **Deutsch** · [Español](CONTRIBUTING.es.md) · [Français](CONTRIBUTING.fr.md) · [Italiano](CONTRIBUTING.it.md) · [Polski](CONTRIBUTING.pl.md) · [Português](CONTRIBUTING.pt.md) · [Türkçe](CONTRIBUTING.tr.md) · [日本語](CONTRIBUTING.ja.md) · [简体中文](CONTRIBUTING.zh-CN.md)

Vielen Dank für Ihre Hilfe. Fehlermeldungen, neue öffentliche Proxy-Quellen, Übersetzungen, Dokumentation und Code sind willkommen.

Sie brauchen nur Hilfe bei der Einrichtung? Der [Telegram-Bot](https://t.me/ProxyWorkbenchBot) führt Sie Schritt für Schritt hindurch. Neuigkeiten und neue Versionen gibt es im [Telegram-Kanal](https://t.me/ProxyWorkbench).

## Schnell helfen

**In fünf Minuten, ohne Code.** Was Sie auf GitHub veröffentlichen, ist öffentlich und zeigt Ihren GitHub-Namen. Wenn Ihnen das schaden kann, posten Sie nichts.

- **[Teilen Sie mit, ob es in Ihrem Netz funktioniert](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml).** Vier Antworten. Daraus entsteht die Tabelle [Wo es funktioniert](../readme/README.de.md#where-it-works).
- **[Stimmen Sie für eine Idee ab](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop)** mit dem Pfeil daneben – oder schlagen Sie Ihre eigene vor.
- **[Senden Sie eine Liste](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml)** kostenloser Proxys oder Server, die sich selbst aktuell hält.
- **[Melden Sie eine Formulierung, die nicht richtig klingt](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml)** in Ihrer Sprache.

**Mit etwas mehr Zeit**

- **Einen Fehler melden:** Nutzen Sie das [Formular](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=bug_report.yml) und nennen Sie Ihr Betriebssystem, die App-Version und was Sie erwartet haben. Die Diagnose unter **Anleitung** hilft sehr.
- **Eine Übersetzung verbessern.** Folgen Sie der [einseitigen Übersetzungsanleitung](../development/translating.md). Mit `python packaging/locale_coverage.py --summary` sehen Sie, bei welchen der 12 Wörterbücher der Benutzeroberfläche Hilfe gebraucht wird.
- **Eine Aufgabe übernehmen:** Suchen Sie nach Issues mit den Markierungen [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) oder [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted) oder nach einem Eintrag in der [Roadmap](https://github.com/DavidVoitenko/proxy-workbench/issues/17).

Alle, deren Änderung übernommen wird, werden im Text der nächsten Version genannt und auf der Startseite gezeigt. Wenn Sie das nicht möchten, schreiben Sie es in den Pull Request. Bitte lesen Sie auch, [wie wir miteinander umgehen](../../.github/CODE_OF_CONDUCT.md).

## Ihr erster Pull Request

1. Wählen Sie ein Issue mit der Markierung [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) und schreiben Sie einen Kommentar dazu, damit niemand sonst dieselbe Aufgabe anfängt. In jedem Issue stehen die betroffenen Dateien und wie Sie das Ergebnis prüfen können.
2. Erstellen Sie einen Fork des Repositorys und folgen Sie der Anleitung unter [Entwicklungsumgebung einrichten](#entwicklungsumgebung-einrichten).
3. Nehmen Sie die Änderung vor und führen Sie die im Issue genannten Tests aus, zum Beispiel `python -m unittest tests.project.test_feature_map`. Führen Sie vor dem Pull Request nach Möglichkeit die gesamte Testsuite mit `python packaging/run_tests.py` aus.
4. Eröffnen Sie einen Pull Request. Beschreiben Sie, was Nutzer vorher und nachher sehen, und nennen Sie die Issue-Nummer (`Fixes #123`).

Fragen können Sie direkt im Issue oder in den [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions) stellen. Englisch oder Russisch ist in Ordnung.

## Sponsoring-Link pflegen

[GitHub Sponsors](../../.github/FUNDING.yml) ist die einzige in diesem Checkout eingerichtete Plattform für Unterstützung. Der Benutzername entspricht dem Inhaber des Upstream-Repositorys. Prüfen Sie vor einer Veröffentlichung, ob der Inhaber ein aktives öffentliches Sponsors-Profil hat und ob Sponsoring für das Repository aktiviert ist. Eine Weiterleitung zu einem normalen Benutzerprofil belegt nicht, dass Spenden möglich sind. Folgen Sie der Anleitung für den [Sponsor-Button von GitHub](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/displaying-a-sponsor-button-in-your-repository).
Wenn Sie einen Fork pflegen, prüfen Sie den Empfänger, bevor Sie Sponsoring aktivieren. Workbench wickelt keine Zahlungen ab, zeigt keine Affiliate-Angebote an und ändert nicht die Prüfungen für Mitwirkende.

## Für Betreuer: die Seite auf GitHub

Die Dateien liegen in `packaging/community`. `python packaging/community/setup_github.py` vergleicht die Markierungen, die Eröffnungsbeiträge der Discussions und die ersten Aufgaben mit der Seite und ändert nichts. Nennen Sie einen Teil und ergänzen Sie `--apply`, um ihn zu schreiben. Jeden Montag zählt der Workflow **Where it works** die Netzwerkmeldungen und aktualisiert die Tabelle und die Bilder in der README. Meldungen mit der Markierung `invalid` werden nicht mitgezählt. Der Text eines Releases nennt die Beteiligten hinter den Commits automatisch.

## Anleitung aktuell halten

Eine Änderung am Verhalten, das Nutzer sehen, braucht die passende Dokumentation im selben Pull Request. Aktualisieren Sie gemeinsam das [englische Handbuch](../program/manual.en.md) und das [russische Handbuch](../program/manual.ru.md), wenn sich die Schritte für Nutzer ändern. Verwenden Sie in beiden Sprachen dieselben Abschnittskennungen, damit beim Sprachwechsel die richtige Stelle erhalten bleibt. Verlinken Sie neue Funktionen im [Dokumentationsverzeichnis](../README.md) mit ihrer ausführlichen Anleitung. Kennzeichnen Sie Funktionen, für die ein Entwicklungs-Checkout nötig ist. Installationsanleitungen in beiden READMEs müssen zu tatsächlich veröffentlichten Versionen passen.

## Module übersichtlich halten

Führen Sie im Checkout `python -I -B -S packaging/module_sizes.py` aus, um die zehn längsten selbst geschriebenen Quelldateien aufzulisten. Für eine Prüfung anhand der vorgeschlagenen Grenze von 2.000 Zeilen führen Sie denselben Befehl mit `--limit 2000` aus. Gezählt werden physische Zeilen in Dateien im Repository, ausgenommen Tests, Kataloge, Daten und die sechs [zusammengefügten Browserdateien](../../frontend/README.md). Neue Dateien müssen vor dem Zählen zum Staging hinzugefügt werden. Die optionale Grenze meldet jede Datei, die sie überschreitet, und beendet den Befehl mit Status 1. Sie verhindert weder eine Veröffentlichung noch einen Merge.

Teilen Sie große Module nach Zuständigkeit auf. Öffentliche Imports müssen weiter funktionieren. Führen Sie dieselben Verhaltenstests vor und nach dem Verschieben aus. Reichen Sie Änderungen am Verhalten getrennt ein, damit Reviewer die beiden Versionen vergleichen können.

## Dateien in den richtigen Ordner legen

[Wo was liegt](../architecture.md) beschreibt, was in welchen Ordner gehört. Falls Ihr Branch oder Pull Request älter als diese Ordnerstruktur ist, geht nichts verloren: Führen Sie `main` in den Branch zusammen und starten Sie `python packaging/layout/move.py`. Das Skript verschiebt Ihre neuen Dateien in die passenden Ordner und korrigiert Imports, Pfade und Links. Wenn Ihnen das Zusammenführen schwerfällt, lassen Sie den Pull Request einfach so, wie er ist – wir übertragen ihn dann mit `packaging/layout/patch.py`.

## Entwicklungsumgebung einrichten

Verwenden Sie Python 3.11 oder neuer und Git. Der [API-Leitfaden](../automation/api.md) beschreibt das Einreichen von Aufgaben, den Fortschritt, Ergebnisse und erneute Versuche.

```sh
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m proxy_workbench --version
```

Unter Windows aktivieren Sie die Umgebung in PowerShell mit `.venv\Scripts\Activate.ps1`. Starten Sie `python -m proxy_workbench`, um die Desktop-Oberfläche zu öffnen.

## Browser-Code

Bearbeiten Sie die Quelldateien für `index.html`, `style.css`, `app.js`, `personal.js`, `providers.js` und `vpn-preview.js` im Ordner [frontend](../../frontend/README.md). Führen Sie `python -I -B -S frontend/build.py --write` aus und committen Sie die geänderten Quelldateien und erzeugten Dateien gemeinsam. Die an Browser ausgelieferten Dateien werden auch von den unveränderten Browsertests verwendet. Andere Skripte und die zehn zusätzlichen Sprachpakete bearbeiten Sie direkt unter `proxy_workbench/ui`.

## Prüfung

Führen Sie dieselben lokalen Tests wie in CI im Stammverzeichnis des Repositorys aus. Die Tests verwenden künstliche Eingaben, lokale Testdateien und temporäre Datenbanken.

```sh
python packaging/run_tests.py
node --check proxy_workbench/ui/app.js
```

Der Testlauf beschränkt Python-Socket- und DNS-Aufrufe während der Tests und der Testsammlung auf Loopback. Jeder externe Versuch lässt den Lauf fehlschlagen, auch wenn die Anwendung die Ausnahme abfängt. Python-Unterprozesse, die die Umgebung des Testlaufs übernehmen und `sitecustomize` laden, verwenden dieselbe Sperre. Andere Programme, auch Node, benötigen eigene lokale Testdaten. Verwenden Sie eine Netzwerksperre des Betriebssystems, wenn Sie den gesamten Prozessbaum offline prüfen.

Die regulären Gateway-Tests verwenden eine simulierte Schnittstelle und prüfen die angeforderte Bind-Adresse, während der Listener Loopback bedient. Um eine echte private LAN-Schnittstelle in einem vertrauenswürdigen Netz zu prüfen, führen Sie separat `python -m unittest tests.support.live_lan.LiveLanRecipeTests` aus. Dabei wird kurzzeitig ein authentifizierter Listener an der ausgewählten Schnittstelle geöffnet. Falls keine private Schnittstelle verfügbar ist, wird die Prüfung übersprungen.

Aktualisieren Sie bei Änderungen an der Steuerungs-API die zugehörigen Routen und das mitgelieferte [OpenAPI-Dokument](../../proxy_workbench/openapi.json) gemeinsam. Prüfen Sie die API mit `python -m unittest tests.web.api.test_apiv1_service tests.proxies.checks.test_api_combined_run`. Der optionale Dauertest der API läuft unter macOS und Linux mit `python -m tests.support.soak_api --seconds 900`.

## Lizenz Ihres Beitrags

Neue Beiträge stehen unter der Lizenz des Ordners, den Sie ändern: GPL-3.0-only in `native/android-vpn`, MIT in `integrations/n8n`, `integrations/home-assistant`, `examples/` und Integrationsrezepten in `integrations/`, AGPL-3.0-only in allen anderen Ordnern.

Mit dem Einsenden eines Beitrags erlauben Sie dem Projektautor (Davyd Voitenko) außerdem, ihn auch unter anderen Bedingungen zu veröffentlichen. Sie behalten Ihr Urheberrecht und das Recht, Ihren eigenen Code überall zu verwenden. Sie müssen nichts unterschreiben.

- Senden Sie nur, was Sie selbst geschrieben haben oder weitergeben dürfen. Nennen Sie bei fremdem Code den Autor, die Adresse und die Lizenz.
- Kopieren Sie keinen Code aus `native/android-vpn` in andere Ordner, sonst überträgt sich die GPL. In die andere Richtung ist es in Ordnung.
- Eine neue Bibliothek kann den Build mit „no known license“ anhalten. [Was Sie dann tun können](../program/licences.md#for-contributors).

[Der ganze Abschnitt auf Englisch](../../CONTRIBUTING.md#license-of-your-contribution)

## Pull Requests

- Beschränken Sie jeden Pull Request auf eine Änderung und fügen Sie Tests hinzu oder aktualisieren Sie sie.
- Beschreiben Sie, was Nutzer vorher und nachher sehen.
- Fügen Sie unter **Unreleased** in der [CHANGELOG.md](../../CHANGELOG.md) eine Zeile hinzu.
- CI muss unter Linux, macOS und Windows erfolgreich sein.

## Sicherheit

Melden Sie Sicherheitslücken vertraulich über [GitHub Security Advisories](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), nicht in einem öffentlichen Issue.

## Verantwortungsvolle Nutzung

Beiträge müssen zum Zweck des Projekts passen: technische Experimente, Verfügbarkeitsmessungen und Qualitätsprüfungen. Siehe [Privacy and responsible use](../privacy.md#before-your-first-check) (auf Englisch).
