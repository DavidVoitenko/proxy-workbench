# Zu Proxy Workbench beitragen

[English](../../CONTRIBUTING.md) · [Русский](CONTRIBUTING.ru.md) · [Українська](CONTRIBUTING.uk.md) · **Deutsch** · [Español](CONTRIBUTING.es.md) · [Français](CONTRIBUTING.fr.md) · [Italiano](CONTRIBUTING.it.md) · [Polski](CONTRIBUTING.pl.md) · [Português](CONTRIBUTING.pt.md) · [Türkçe](CONTRIBUTING.tr.md) · [日本語](CONTRIBUTING.ja.md) · [简体中文](CONTRIBUTING.zh-CN.md)

Vielen Dank für Ihre Hilfe. Fehlermeldungen, neue öffentliche Proxy-Quellen, Übersetzungen, Dokumentation und Code sind willkommen.

Sie brauchen nur Hilfe bei der Einrichtung? Der [Telegram-Bot](https://t.me/ProxyWorkbenchBot) führt Sie Schritt für Schritt. Neuigkeiten und neue Versionen gibt es im [Telegram-Kanal](https://t.me/ProxyWorkbench).

## Schnell helfen

- **Einen Fehler melden:** Eröffnen Sie ein [Issue](https://github.com/DavidVoitenko/proxy-workbench/issues) mit Ihrem Betriebssystem, der App-Version und einer Beschreibung dessen, was Sie erwartet haben. Die Diagnose unter **Anleitung** hilft sehr.
- **Eine Quelle vorschlagen:** Fügen Sie sie mit der URL und dem Format der bereitgestellten Liste zu [Issue Nr. 6](https://github.com/DavidVoitenko/proxy-workbench/issues/6) hinzu.
- **Eine Übersetzung verbessern.** Folgen Sie der [kurzen Übersetzungsanleitung](../development/translating.md). Mit `python packaging/locale_coverage.py --summary` sehen Sie, bei welchen der 12 Wörterbücher der Benutzeroberfläche Hilfe gebraucht wird.
- **Eine Aufgabe übernehmen:** Suchen Sie nach Issues mit den Markierungen [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) oder [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted) oder nach einem Eintrag in der [Roadmap](https://github.com/DavidVoitenko/proxy-workbench/issues/17).

## Ihr erster Pull Request

1. Wählen Sie ein Issue mit der Markierung [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) und schreiben Sie einen Kommentar dazu, damit niemand sonst dieselbe Aufgabe anfängt. In jedem Issue stehen die betroffenen Dateien und wie Sie das Ergebnis prüfen können.
2. Erstellen Sie einen Fork des Repositorys und folgen Sie der Anleitung unter [Entwicklungsumgebung einrichten](#entwicklungsumgebung-einrichten).
3. Nehmen Sie die Änderung vor und führen Sie die im Issue genannten Tests aus, zum Beispiel `python -m unittest tests.project.test_feature_map`. Führen Sie vor dem Pull Request nach Möglichkeit die gesamte Testsuite mit `python packaging/run_tests.py` aus.
4. Eröffnen Sie einen Pull Request. Beschreiben Sie, was Nutzer vorher und nachher sehen, und nennen Sie die Issue-Nummer (`Fixes #123`).

Fragen können Sie direkt im Issue oder in den [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions) stellen. Englisch oder Russisch ist in Ordnung.

## Sponsoring-Link pflegen

[GitHub Sponsors](../../.github/FUNDING.yml) ist die einzige in diesem Checkout eingerichtete Plattform für Unterstützung. Der Benutzername entspricht dem Inhaber des Upstream-Repositorys. Prüfen Sie vor einer Veröffentlichung, ob der Inhaber ein aktives öffentliches Sponsors-Profil hat und ob Sponsoring für das Repository aktiviert ist. Eine Weiterleitung zu einem normalen Benutzerprofil belegt nicht, dass Spenden möglich sind. Folgen Sie der Anleitung für den [Sponsor-Button von GitHub](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/displaying-a-sponsor-button-in-your-repository).
Wenn Sie einen Fork pflegen, prüfen Sie den Empfänger, bevor Sie Sponsoring aktivieren. Workbench wickelt keine Zahlungen ab, zeigt keine Affiliate-Angebote an und ändert nicht die Prüfungen für Mitwirkende.

## Anleitung aktuell halten

Eine Änderung am Verhalten, das Nutzer sehen, braucht die passende Dokumentation im selben Pull Request. Aktualisieren Sie gemeinsam das [englische Handbuch](../program/manual.en.md) und das [russische Handbuch](../program/manual.ru.md), wenn sich die Schritte für Nutzer ändern. Verwenden Sie in beiden Sprachen dieselben Abschnittskennungen, damit beim Sprachwechsel die richtige Stelle erhalten bleibt. Verlinken Sie neue Funktionen im [Dokumentationsverzeichnis](../README.md) mit ihrer ausführlichen Anleitung. Kennzeichnen Sie Funktionen, für die ein Checkout zur Entwicklung nötig ist. Installationsanleitungen in beiden READMEs müssen zu tatsächlich veröffentlichten Versionen passen.

## Module übersichtlich halten

Führen Sie im Checkout `python -I -B -S packaging/module_sizes.py` aus, um die zehn längsten selbst geschriebenen Quelldateien aufzulisten. Für eine Prüfung anhand der vorgeschlagenen Grenze von 2.000 Zeilen führen Sie denselben Befehl mit `--limit 2000` aus. Gezählt werden physische Zeilen in Dateien im Repository, ausgenommen Tests, Kataloge, Daten und die sechs [zusammengefügten Browserdateien](../../frontend/README.md). Neue Dateien müssen vor dem Zählen zum Staging hinzugefügt werden. Die optionale Grenze meldet jede Datei, die sie überschreitet, und beendet den Befehl mit Status 1. Sie verhindert weder eine Veröffentlichung noch einen Merge.

Teilen Sie große Module nach Zuständigkeit auf. Öffentliche Imports müssen weiter funktionieren. Führen Sie dieselben Verhaltenstests vor und nach dem Verschieben aus. Reichen Sie Änderungen am Verhalten getrennt ein, damit Reviewer die beiden Versionen vergleichen können.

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

Bearbeiten Sie die Quelldateien für `index.html`, `style.css`, `app.js`, `personal.js`, `providers.js` und `vpn-preview.js` im Ordner [frontend](../../frontend/README.md). Führen Sie `python -I -B -S frontend/build.py --write` aus und übernehmen Sie die geänderten Quelldateien und erzeugten Dateien gemeinsam. Die an Browser ausgelieferten Dateien werden auch von den unveränderten Browsertests verwendet. Andere Skripte und die zehn zusätzlichen Sprachpakete bearbeiten Sie direkt unter `proxy_workbench/ui`.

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

Mit dem Einsenden eines Beitrags erlauben Sie dem Projektautor (Davyd Voitenko) außerdem, ihn auch unter anderen Bedingungen zu veröffentlichen. Sie behalten Ihr Urheberrecht und das Recht, Ihren eigenen Code überall zu verwenden. Sie müssen nichts unterschreiben. [Der ganze Abschnitt auf Englisch](../../CONTRIBUTING.md#license-of-your-contribution)

## Pull Requests

- Beschränken Sie jeden Pull Request auf eine Änderung und fügen Sie Tests hinzu oder aktualisieren Sie sie.
- Beschreiben Sie, was Nutzer vorher und nachher sehen.
- Fügen Sie unter **Unreleased** in der [CHANGELOG.md](../../CHANGELOG.md) eine Zeile hinzu.
- CI muss unter Linux, macOS und Windows erfolgreich sein.

## Sicherheit

Melden Sie Sicherheitslücken vertraulich über [GitHub Security Advisories](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), nicht in einem öffentlichen Issue.

## Verantwortungsvolle Nutzung

Beiträge müssen zum Zweck des Projekts passen: technische Experimente, Verfügbarkeitsmessungen und Qualitätsprüfungen. Siehe [Privacy and responsible use](../privacy.md#before-your-first-check) (auf Englisch).
