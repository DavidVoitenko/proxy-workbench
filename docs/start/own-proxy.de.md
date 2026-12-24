---
layout: guide
lang: de
title: "Über meinen eigenen Proxy verbinden"
description: "Fügen Sie die Angaben des Anbieters ein. Die App prüft den Proxy für Ihre Websites und verbindet Sie."
entrance: open
order: 4
---

# Über meinen eigenen Proxy verbinden

[English](own-proxy.md)

Sie haben einen Proxy gekauft und möchten mit Computer oder Handy darüber ins Internet, wie mit einem VPN. Sie müssen nichts umschreiben: Die App erkennt eine einzelne Zeile, eine Tabelle, eine E-Mail mit „Login: … Passwort: …“ und auch einen Telegram-Link.

**Der Knopf, den Sie brauchen: Prüfen und verbinden**

## Am Computer

1. Kopieren Sie alles, was Ihnen der Anbieter geschickt hat.
2. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Drücken Sie **Ich habe einen eigenen Proxy** und fügen Sie das Kopierte in das Feld ein.
4. Drücken Sie **Prüfen und verbinden**. Die App erkennt den Proxy-Typ, prüft, ob sich Websites damit öffnen lassen, und verbindet Sie.
5. Sobald **Sie sind verbunden** angezeigt wird, sehen Sie sich das Land an. Hat der Anbieter ein Land genannt, während Websites ein anderes erkennen, weist die App Sie darauf hin.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="Die Nachricht des Anbieters im Feld, darunter die Taste Prüfen und verbinden" width="440">

## Auf dem Handy

- **Android:** Öffnen Sie [Workbench VPN](phone-android.de.md), tippen Sie auf **Mehr**, dann auf **Eigener Server oder Proxy**. Fügen Sie die Zeile ein und tippen Sie auf **Prüfen und verbinden**.
- **iPhone:** Fügen Sie den Proxy am Computer hinzu und [übertragen Sie ihn mit einem Code](phone-iphone.de.md#3-mit-eigenem-proxy).

## Eine oder mehrere Adressen

- **Mehrere Proxys.** Fügen Sie alle ein, einen pro Zeile. Die App nutzt den schnellsten und wechselt, wenn einer ausfällt. Wenn keiner Ihrer Proxys antwortet, fragt sie Sie, bevor sie einen kostenlosen Server nimmt. Bis Sie antworten, öffnen sich keine Websites.
- **Immer dieselbe Adresse.** Öffnen Sie **Alle Wege und Einstellungen → Für Fortgeschrittene → Meine Server** und klicken Sie neben einem Proxy auf **Verwenden**. Die App bleibt dann bei diesem Proxy.
- **Eine neue Adresse bei jeder Verbindung.** Das ist für Programme gedacht, nicht für einen Browser: [Eine Adresse für mein Programm](one-address.de.md).
- **Eine lange Liste für Ihre Website prüfen.** Siehe [Meine eigene Liste prüfen](check-my-list.de.md).

**Gut zu wissen.** Der Anbieter sieht, welche Websites Sie öffnen. Ein normaler Proxy verschlüsselt die Verbindung nicht. Deshalb sehen auch Ihr Internetanbieter und der Betreiber des WLANs, welche Websites Sie öffnen.

## Wenn es nicht funktioniert

- **„Falscher Benutzername oder falsches Passwort“.** Kopieren Sie beides noch einmal. Manche Anbieter erlauben den Zugang nur von einer Internetadresse aus, die Sie in Ihrem Konto auf deren Website eingetragen haben.
- **Der Proxy antwortet nicht.** Prüfen Sie im Kundenkonto, ob er bezahlt und eingeschaltet ist.
- **Die App fragt nach dem Proxy-Typ.** Suchen Sie in der Nachricht des Anbieters nach HTTP, HTTPS oder SOCKS5 und wählen Sie den passenden Typ.
- **SOCKS4.** Diesen veralteten Typ kann das VPN nicht nutzen. Fragen Sie den Anbieter nach SOCKS5.
- **Eine Website lehnt die Adresse ab.** Viele Menschen nutzen denselben Proxy. Fragen Sie nach einer anderen Adresse.

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
