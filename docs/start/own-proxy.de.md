---
layout: guide
lang: de
title: "Über meinen eigenen Proxy verbinden"
description: "Fügen Sie die Angaben des Anbieters ein. Die App prüft den Proxy für Ihre Webseiten und verbindet Sie."
entrance: open
order: 4
---

# Über meinen eigenen Proxy verbinden

[English](own-proxy.md)

Sie haben einen Proxy gekauft oder bei der Arbeit erhalten. Sie müssen die Nachricht des Anbieters nicht umschreiben. Die App erkennt eine einzelne Zeile, eine Tabelle, eine E-Mail mit „Login: … Passwort: …“ und auch einen Telegram-Link.

**Die Taste, die Sie brauchen: Hinzufügen und verbinden**

## Am Computer

1. Kopieren Sie alles, was Ihnen der Anbieter geschickt hat.
2. Öffnen Sie Proxy Workbench und wählen Sie links **Offenes Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../download-warnings.md#if-your-system-warns-about-a-download).
3. Drücken Sie **Mein eigener Server oder Proxy** und fügen Sie die Angaben ein.
4. Drücken Sie **Hinzufügen und verbinden**. Die App erkennt den Proxy-Typ, prüft, ob sich Webseiten damit öffnen lassen, und verbindet Sie.
5. Sobald **Verbunden** angezeigt wird, sehen Sie sich das Land an. Die App weist Sie darauf hin, wenn es nicht dem versprochenen Land entspricht.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="Eingefügter Proxy nach der Prüfung mit Land und Antwortzeit" width="440">

## Auf dem Handy

- **Android:** Öffnen Sie [Workbench VPN](phone-android.de.md), tippen Sie auf **Mehr**, dann auf **Eigener Server** und **Haben Sie einen Proxy?**
- **iPhone:** Fügen Sie den Proxy am Computer hinzu und [übertragen Sie ihn mit einem Code](phone-iphone.de.md#1-mit-eigenem-server).

## Eine oder mehrere Adressen

- **Mehrere Proxys.** Fügen Sie alle ein, einen pro Zeile. Die App nutzt den schnellsten und wechselt, wenn einer ausfällt.
- **Immer dieselbe Adresse.** Wählen Sie unter **Alle Wege und Einstellungen → Meine Schlüssel auswählen oder prüfen** einen Proxy aus. Die App bleibt dann bei diesem Proxy.
- **Eine neue Adresse bei jeder Verbindung.** Das ist für Programme gedacht, nicht für einen Browser: [Eine Adresse für mein Programm](one-address.de.md).
- **Eine lange Liste für Ihre Webseite prüfen.** Siehe [Meine eigene Liste prüfen](check-my-list.de.md).

**Gut zu wissen.** Der Anbieter sieht, welche Webseiten Sie öffnen. Ein einfacher Proxy verbirgt das auch nicht vor Ihrem Netzwerk.

## Wenn es nicht funktioniert

- **„Benutzername oder Passwort falsch“.** Kopieren Sie beides noch einmal. Manche Anbieter erlauben den Zugang nur von einer Adresse aus, die Sie im Kundenkonto angegeben haben.
- **Der Proxy antwortet nicht.** Prüfen Sie im Kundenkonto, ob er bezahlt und eingeschaltet ist.
- **Die App fragt nach dem Proxy-Typ.** Suchen Sie in der Nachricht des Anbieters nach HTTP, HTTPS oder SOCKS5 und wählen Sie den passenden Typ.
- **SOCKS4.** Diesen veralteten Typ kann das VPN nicht nutzen. Fragen Sie den Anbieter nach SOCKS5.
- **Eine Webseite lehnt die Adresse ab.** Viele Menschen nutzen denselben Proxy. Fragen Sie nach einer anderen Adresse.
