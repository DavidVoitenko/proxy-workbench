---
layout: guide
lang: de
title: "Die eigene Proxy-Liste prüfen"
description: "Fügen Sie Ihre Liste ein und sehen Sie, welche Proxys die Website öffnen, die Sie brauchen."
entrance: proxies
order: 13
---

# Die eigene Proxy-Liste prüfen

[English](check-my-list.md)

Sie haben eine Liste mit Proxys und möchten wissen, welche davon die Website öffnen, die Sie brauchen.

**Diesen Knopf brauchen Sie: Finden und prüfen**

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Quellen**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../download-warnings.md#if-your-system-warns-about-a-download) (auf Englisch).
2. Entfernen Sie das Häkchen bei **Proxys aus Quellen laden**. Jetzt nimmt die App nichts mehr aus öffentlichen Listen dazu.
3. Fügen Sie unter **Eigene Liste hinzufügen** Ihre Proxys ein, einen pro Zeile. Sie sehen so aus: `203.0.113.5:8080` oder `socks5://203.0.113.5:1080`. Sie können auch auf **↑ TXT-Datei wählen** klicken.
4. Wählen Sie links **Scan** und klicken Sie auf **Schnellstart**, falls er noch nicht aufgeklappt ist.
5. Wählen Sie bei **Wofür brauchen Sie den Proxy?** den Eintrag **Meine Website** und geben Sie die Adresse einer Website ein, die Sie prüfen dürfen.
6. Tragen Sie bei **Stoppen nach Funden** ein, wie viele Proxys Ihre Liste hat. Sonst hört die App bei 20 auf.
7. Klicken Sie auf **Finden und prüfen**. Die Zeile darunter zählt die Proxys, die funktionieren.
8. Klicken Sie auf **Kopieren**, um sie zu übernehmen, oder auf **Ergebnisse**, um zu sehen, wie schnell jeder einzelne ist.

![Die Seite „Quellen“: links öffentliche Listen, rechts Ihre eigene Liste](../assets/screenshots/sources-dark.png)

## Wenn es nicht geklappt hat

- **Ihre Proxys haben einen Benutzernamen und ein Passwort.** Diese Liste nimmt sie nicht an. Nutzen Sie stattdessen [Meine Proxys](../personal.md) (auf Englisch).
- **Es wurde nichts gefunden.** Öffnen Sie **Ergebnisse** und wählen Sie **Fehlgeschlagen**, dann sehen Sie die Gründe. Steht in den Zeilen kein Protokoll, setzen Sie unter **Quellen** das Häkchen bei **Für Adressen ohne Protokoll HTTP, SOCKS4 und SOCKS5 ausprobieren**.
- **Da stehen Adressen, die nicht von Ihnen sind.** Die App merkt sich, was sie früher gesammelt hat.
- **Die Zeit hat nicht für alle gereicht.** Diese schnelle Prüfung hört nach drei Minuten auf. Nehmen Sie für eine lange Liste das vollständige Formular auf der Seite **Scan**. [Das Handbuch](../manual.en.md#check) (auf Englisch) erklärt es.

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
