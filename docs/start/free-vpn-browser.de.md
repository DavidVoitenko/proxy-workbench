---
layout: guide
lang: de
title: "Kostenlose VPN-Erweiterung für Chrome, Edge und Firefox"
description: "Laden Sie die Open-Source-Browser-Erweiterung ohne Installation einer Desktop-App und ohne Adminrechte in Chrome, Edge, Brave, Opera oder Firefox."
entrance: open
order: 66
---

# Kostenlose VPN-Erweiterung für Chrome, Edge und Firefox

[English](free-vpn-browser.md)

Die Browser-Erweiterung von Proxy Workbench leitet nur diesen Browser über geprüfte kostenlose Proxys, Ihren eigenen Proxy oder das lokale Gateway. Sie ist kostenlos, Open Source, braucht kein Konto und funktioniert ohne Installation einer Desktop-App und ohne Administratorrechte.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.de.html">Proxy Workbench herunterladen</a></p>

## So laden Sie die Browser-Erweiterung

1. Laden Sie das ZIP-Archiv für Ihren Browser aus der [Erweiterungs-Anleitung](extension.de.md#archiv-herunterladen) herunter (Chrome/Edge/Brave/Opera/Vivaldi/Yandex oder Firefox 109+) und entpacken Sie es in einen festen Ordner, den Sie nicht wieder löschen.
2. **Chrome, Edge, Brave, Opera:** Öffnen Sie `chrome://extensions` (oder `edge://extensions`, `brave://extensions`, `opera://extensions`), schalten Sie **Entwicklermodus** ein, klicken Sie auf **Entpackte Erweiterung laden** und wählen Sie den Ordner mit `manifest.json`.
3. **Firefox:** Öffnen Sie `about:debugging#/runtime/this-firefox`, klicken Sie auf **Temporäres Add-on laden** und wählen Sie `manifest.json` (Firefox entfernt temporäre Add-ons beim Schließen; laden Sie es nach einem Neustart daher erneut).
4. Klicken Sie auf das Symbol der Erweiterung, wählen Sie **Kostenlose geprüfte Proxys** (oder **Mein Proxy** / **Lokales Gateway**), wählen Sie ein **Land** und klicken Sie auf **Verbinden**.
5. Lesen Sie die Warnung zu kostenlosen Proxys einmal, warten Sie, bis auf dem Symbol **ON** steht, und klicken Sie auf **Trennen**, wenn Sie fertig sind.

Kostenlose Proxys gehören Fremden und leiten nur `https://` und `wss://` weiter (einfaches `http://` wird auf ausgewählten Websites blockiert). Geben Sie darüber niemals Passwörter ein und öffnen Sie keine Bankseiten ([Wie sicher ist das?](is-it-safe.de.md)). Sie können auch **Nur diese Website**, **Nur dieser Tab** (Firefox), **Nur aufgelistete Websites**, **Proxy umgehen** und **WebRTC bei Verbindung einschränken** wählen ([vollständige Anleitung](extension.de.md)).

## Schützt die Browser-Erweiterung auch andere Programme auf meinem Computer?

Nein. Eine Browser-Erweiterung ist nur ein Proxy für diesen einen Browser und kein VPN für das ganze Gerät. Andere Browser und Desktop-Programme gehen direkt ins Netz. Für den ganzen Computer installieren Sie die Desktop-App ([Verbinden-Anleitung](connect.de.md), [Ganzer Computer](whole-computer.de.md)).

## Warum gibt es sie noch nicht im Chrome Web Store oder bei Firefox Add-ons?

Die Erweiterung ist noch nicht in Browser-Stores veröffentlicht, deshalb laden Sie sie manuell aus dem offiziellen ZIP-Archiv. Updates kommen nicht automatisch: Laden Sie das neue Archiv herunter, ersetzen Sie die Dateien im selben Ordner und laden Sie die Erweiterung dort neu.

## Was ist mit Safari auf einem Mac?

Keines der beiden Archive funktioniert in Safari, weil Safari eine eigene native Erweiterung und eine Apple-Signatur verlangt. Installieren Sie stattdessen die Mac-Desktop-App; Safari nutzt deren Systemproxy automatisch ([Safari-auf-dem-Mac-Anleitung](safari-mac.de.md)).

## Wenn es nicht geklappt hat

- **Der Entwicklermodus lässt sich nicht einschalten.** Eine Firmen- oder Schulrichtlinie blockiert manuelle Erweiterungen in diesem Browser.
- **Nach 12 Versuchen kein funktionierender Proxy gefunden.** Wählen Sie ein anderes Land, klicken Sie auf **Liste aktualisieren** oder versuchen Sie es später erneut.
- **Ihre Bank oder eine lokale Website funktioniert nicht.** Fügen Sie die Domain unter **Proxy umgehen** hinzu und klicken Sie auf **Speichern**.
- **GitHub und Spiegelserver sind blockiert.** Nutzen Sie stattdessen **Mein Proxy** oder den Modus **Lokales Gateway**.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
