---
layout: guide
lang: de
title: "Browser-Erweiterung mit einer Taste"
description: "Laden Sie die Erweiterung in Chrome, Edge, Brave, Opera oder Firefox, um nur diesen Browser über geprüfte kostenlose Proxys, Ihren eigenen Proxy oder das lokale Gateway zu leiten."
entrance: open
order: 3.5
---

# Browser-Erweiterung mit einer Taste

[English](extension.md)

Die Erweiterung eignet sich für einen Computer, auf dem nichts installiert werden kann. Sie ändert die Adresse nur für diesen Browser und benötigt keine Administratorrechte.

**Die benötigte Taste: Verbinden**

## Archiv herunterladen

- Für Chrome, Edge, Brave und Opera: [proxy-workbench-extension-chrome.zip](https://davidvoitenko.github.io/proxy-workbench/assets/extension/proxy-workbench-extension-chrome.zip)
- Für Firefox 109 oder neuer: [proxy-workbench-extension-firefox.zip](https://davidvoitenko.github.io/proxy-workbench/assets/extension/proxy-workbench-extension-firefox.zip)

In den Browser-Stores gibt es die Erweiterung noch nicht, deshalb laden Sie sie von Hand. Sie brauchen kein Python und kein anderes Programm. Wenn der Download nicht startet, holen Sie dieselben Dateien [von GitHub](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension).

## In Chrome, Edge, Brave und Opera installieren

1. Entpacken Sie das Archiv in einen Ordner, der an seinem Platz bleibt, zum Beispiel in Ihren Dokumenten. Der Browser liest die Erweiterung von dort. Löschen oder verschieben Sie den Ordner deshalb nicht.
2. Öffnen Sie die Erweiterungsseite: `chrome://extensions`, `edge://extensions`, `brave://extensions` oder `opera://extensions`.
3. Aktivieren Sie den **Entwicklermodus**.
4. Klicken Sie auf **Entpackte Erweiterung laden** und wählen Sie den Ordner mit `manifest.json` aus.
5. Heften Sie Proxy Workbench an die Symbolleiste an.

Eine neue Version kommt nicht von selbst. Laden Sie das Archiv erneut herunter, ersetzen Sie die Dateien im selben Ordner und klicken Sie auf den runden Pfeil auf der Karte der Erweiterung.

## In Firefox installieren

1. Entpacken Sie das Archiv in einen Ordner.
2. Öffnen Sie `about:debugging#/runtime/this-firefox`.
3. Klicken Sie auf **Temporäres Add-on laden** und wählen Sie `manifest.json` aus diesem Ordner.

Firefox behält ein auf diese Weise geladenes Add-on nur, bis Sie den Browser schließen. Nach jedem Start laden Sie `manifest.json` erneut. Das bleibt so, bis die Erweiterung im Store ist.

## So verwenden Sie die Erweiterung

1. Klicken Sie auf das Erweiterungssymbol und wählen Sie eine Quelle:
   - **Kostenlose geprüfte Proxys**: HTTP- und SOCKS5-Proxys, die GitHub Actions für dieses Projekt alle drei Stunden prüft, mit Ersatz über Spiegelserver.
   - **Mein Proxy**: Host, Port und optional Benutzername und Passwort. Bei einem Proxy mit Anmeldung klicken Sie auf **Proxy-Anmeldung erlauben**.
   - **Lokales Gateway**: Proxy Workbench auf diesem Computer (standardmäßig `127.0.0.1:8899`).
2. Wählen Sie bei kostenlosen Proxys **Land** (anfangs ist **Am schnellsten** ausgewählt) und klicken Sie auf **Verbinden**.
3. Vor dem ersten kostenlosen Proxy zeigt die Erweiterung eine Warnung an. Lesen Sie sie und klicken Sie auf **Verstanden, verbinden**.
4. Die Erweiterung prüft die Kandidaten der Reihe nach, bis zu 12 Adressen mit jeweils höchstens 6 Sekunden, und zeigt den Fortschritt an: **Proxy 3 von 12 wird geprüft**.
5. Wenn das Symbol **ON** anzeigt, öffnen Sie Ihre Website. Wenn Sie fertig sind, klicken Sie auf **Trennen**.

## Welche Websites über den Proxy laufen

Öffnen Sie **Einstellungen** im Erweiterungsfenster:

- **Alle Websites** oder **Nur aufgelistete Websites** (mit Schnellschaltflächen für YouTube, Instagram, X, ChatGPT, Discord und Spotify sowie einem Feld für eigene Domains).
- **Proxy umgehen**: Domains wie die von Banken, die direkt erreichbar sein müssen. `localhost` und private IP-Bereiche gehen immer direkt.

## Was Sie wissen sollten

- **Nur dieser Browser.** Die Erweiterung ändert nicht die Verbindung des ganzen Computers und ist kein System-VPN. Andere Programme gehen direkt ins Internet.
- **Server von Fremden.** Kostenlose Proxys gehören anderen. Deren Betreiber sehen, welche Websites Sie öffnen. Geben Sie darüber keine Passwörter ein und öffnen Sie keine Bankseiten.
- **Nur HTTPS.** Über einen kostenlosen Proxy laufen nur `https://`- und `wss://`-Adressen. Einfache `http://`-Seiten werden gestoppt, statt unverschlüsselt gesendet.
- **WebRTC.** Während die Verbindung besteht, setzt die Erweiterung, sofern der Browser es zulässt, `webRTCIPHandlingPolicy` auf `disable_non_proxied_udp`. Verhindert eine Browserrichtlinie diese Einstellung, kann WebRTC weiterhin Ihre echte Adresse anzeigen.
- **Länderangaben.** Die einfache Datei `proxies.txt` enthält keine Länderangabe pro Zeile. Wenn die Metadaten nur Anzahlen pro Land aufführen, weist die Erweiterung ehrlich darauf hin.
- **Keine Datenerfassung.** Es werden keine Daten erfasst oder irgendwohin gesendet. Die Einstellungen bleiben in diesem Browser.

## Wenn es nicht funktioniert

- **Der Entwicklermodus kann nicht aktiviert werden.** Die Person, die diesen Computer verwaltet, hat das verboten, und die Erweiterung kann dort nicht geladen werden.
- **Kein funktionierender Proxy gefunden.** Die Erweiterung hat bis zu 12 Adressen geprüft und den Proxy ausgeschaltet. Wählen Sie ein anderes Land, klicken Sie auf **Liste aktualisieren** oder versuchen Sie es später erneut.
- **Die Proxy-Liste von GitHub oder den Spiegelservern konnte nicht geladen werden.** Dieses Netzwerk blockiert GitHub und seine Spiegelserver. Verwenden Sie **Mein Proxy** oder **Lokales Gateway**.
- **Ein Proxy fällt während der Nutzung aus.** Bei kostenlosen Proxys versucht die Erweiterung den nächsten Kandidaten und aktualisiert das Symbol (`...` während der Suche, `ON` bei Verbindung, `X` bei einem Fehler). Ihr eigener Proxy und das lokale Gateway wechseln nie zu einem fremden Server.
- **Ihre Bank oder eine lokale Website funktioniert nicht.** Fügen Sie ihre Domain unter **Proxy umgehen** hinzu und klicken Sie auf **Speichern**.
- **Ihr eigener Proxy mit Passwort funktioniert nicht.** Prüfen Sie Benutzername und Passwort und klicken Sie auf **Proxy-Anmeldung erlauben**.
- **Sie brauchen ein VPN für den ganzen Computer.** Verwenden Sie die Proxy Workbench Desktop-App: [Gesperrte Websites mit einer Taste öffnen](connect.de.md).

## Selbst erstellen

Die Archive werden aus dem Ordner [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser) erstellt. Wenn Sie sie selbst erstellen möchten, nehmen Sie den Quellcode und führen Sie diesen Befehl mit Python 3.11 oder neuer aus. Er erzeugt dieselben Dateien:

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Funktioniert etwas nicht? Fragen Sie eine KI oder [schreiben Sie an das Projekt](https://github.com/DavidVoitenko/proxy-workbench/discussions).
