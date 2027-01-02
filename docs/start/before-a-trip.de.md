---
layout: guide
lang: de
title: "Vor der Reise vorbereiten"
description: "Speichern Sie die App, eine Serverreserve und Offline-Dateien, solange Ihr normales Internet noch funktioniert."
entrance: open
order: 35
---

# Vor der Reise vorbereiten

[English](before-a-trip.md)

Sie reisen an einen Ort, an dem die Download-Seite oder die üblichen Server gesperrt sein können. Deshalb sollten Sie die App und funktionierende Server vorher bereithalten.

## Reisepaket mit einem Klick erstellen

1. Öffnen Sie **Werkzeuge** und klicken Sie auf **Reisepaket**.
2. Wählen Sie Ihr Zielland, das Ausgabeformat (**ZIP-Archiv** oder **Ordner**) und die benötigten Installationsdateien (Windows, Mac, Linux, Android). Lassen Sie **Einrichtungsdateien für iPhone hinzufügen** angekreuzt, wenn Sie ein iPhone mitnehmen.
3. Klicken Sie auf **Größe und Inhalt anzeigen**. Die App zeigt vor dem Download die Gesamtgröße, die Downloadgröße und die Prüfmethode an. Bereits geprüfte Installationsdateien auf diesem Computer werden ohne erneuten Download wiederverwendet.
4. Klicken Sie auf **Reisepaket erstellen**. Die App:
   - speichert aktuelle signierte Serverlisten (`servers/`) mit Priorität für das gewählte Land sowie eine verschlüsselte Datei `.pwopen` (das Passwort wird getrennt angezeigt und **nicht** im Paket gespeichert);
   - lädt die gewählten Installationsdateien herunter, vergleicht sie mit den SHA-256-Prüfsummen der Veröffentlichung und prüft den Dateityp (`installers/`);
   - fügt iPhone-Profile hinzu (`iphone/`: sing-box JSON und Clash YAML);
   - erstellt ein kurzes Merkblatt in Ihrer Sprache (`README-<lang>.html` und `README-<lang>.txt`) sowie `SHA256SUMS.txt`.
5. Schreiben Sie das Passwort für die `.pwopen`-Datei getrennt auf Papier und kopieren Sie den Ordner oder das ZIP auf einen USB-Stick oder ein Handy.

Derselbe Vorgang funktioniert auch in der Befehlszeile (ersetzen Sie `XX` durch einen zweistelligen ISO-Ländercode):

```sh
proxy-workbench unblock tripkit plan XX --platform windows-x64 --format zip --lang en
proxy-workbench unblock tripkit build XX --platform windows-x64 --format zip --lang en --yes
proxy-workbench unblock tripkit verify path/to/kit.zip
```

Wenn Sie bereits eine `.pwpack`-Datei haben ([Die App ohne Internet weitergeben](without-internet.de.md)), übergeben Sie `--pack file.pwpack`, um das Paket ohne erneuten Download zu erstellen.

## Manuelle Schritte

1. Aktualisieren Sie Proxy Workbench auf Ihrem Computer und Android-Handy, solange Sie noch normales Internet haben. Speichern Sie die Installationsdatei von der [Download-Seite](https://proxyworkbench.com/download.de.html) auf einem USB-Stick oder Handy und [prüfen Sie die Prüfsumme](../program/download-warnings.md).
2. Öffnen Sie **Internet → Land** (auf Android: **Länder**), prüfen Sie ein paar Länder, die Sie brauchen könnten, und tippen Sie bei funktionierenden Servern auf den Stern, damit die App sie zuerst probiert ([Ein Land auswählen](choose-country.de.md)).
3. Legen Sie eine Reserve im normalen WLAN an: Klicken Sie am Computer einmal auf **Verbinden** und erlauben Sie kostenlose Server mit **Verstanden, verbinden**, damit die App bis zu 200 Server speichert. Öffnen Sie auf Android **Mehr → Eingeschränkte Netze** und tippen Sie auf **Vorbereiten** ([Es öffnen sich nur erlaubte Websites](allowed-sites-only.de.md)).
4. Wenn Sie einen eigenen Server haben, fügen Sie ihn unter **Ich habe einen eigenen Proxy** hinzu und prüfen Sie, ob die Verbindung klappt ([Eigenen Server verbinden](i-have-a-key.de.md)). Kostenlose Server kommen und gehen und sind für Passwörter oder Online-Banking nicht sicher.
5. Erstellen Sie eine Offline-Sicherungsdatei `.pwopen` unter **Alle Wege und Einstellungen → App teilen → GitHub nicht erreichbar? → Ohne Internet weitergeben → Datei erstellen**, und schreiben Sie das Passwort getrennt auf Papier ([Die App ohne Internet weitergeben](without-internet.de.md)).
6. Wenn Sie im WLAN von Cafés und Hotels automatischen Schutz möchten, öffnen Sie **Alle Wege und Einstellungen → Wählen, welche Seiten über die Verbindung gehen → Fremde Netze** und schalten Sie **VPN in Netzen einschalten, die ich nicht als meine markiert habe** ein. Prüfen Sie vor der Reise die örtlichen Regeln ([Ist ein VPN bei Ihnen legal?](is-vpn-legal.de.md)).

## Wenn es nicht geklappt hat

- **Die Reserve ist leer oder veraltet.** Erlauben Sie vor der Abreise am Computer im normalen WLAN einmal kostenlose Server oder tippen Sie auf Android erneut auf **Vorbereiten**.
- **Die Download-Seite öffnet sich nach der Ankunft nicht.** Installieren Sie die App von Ihrem USB-Stick oder aus der `.pwopen`-Datei, oder geben Sie sie von einem zweiten Gerät über WLAN weiter ([Die App ohne Internet weitergeben](without-internet.de.md)).
- **Am Zielort ist die VPN-Nutzung eingeschränkt.** Prüfen Sie zuerst die örtlichen Gesetze und lassen Sie die App ausgeschaltet, wo es nötig ist ([Ist ein VPN bei Ihnen legal?](is-vpn-legal.de.md)).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
