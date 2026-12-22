---
layout: guide
lang: de
title: "Meine eigene Proxy-Liste prüfen"
description: "Fügen Sie Ihre Liste ein und sehen Sie, welche Proxys die gewünschte Website öffnen."
entrance: proxies
order: 21
---

# Meine eigene Proxy-Liste prüfen

[English](check-my-list.md)

Sie haben eine Liste mit Proxys und möchten wissen, welche davon die gewünschte Website öffnen.

**Diesen Knopf brauchen Sie: Suchen und prüfen**

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Quellen**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../download-warnings.md#if-your-system-warns-about-a-download).
2. Deaktivieren Sie **Proxys aus Quellen laden**. Jetzt fügt die App nichts aus offenen Listen hinzu.
3. Fügen Sie Ihre Proxys unter **Eigene Liste hinzufügen** ein, einen pro Zeile. Sie sehen etwa so aus: `203.0.113.5:8080` oder `socks5://203.0.113.5:1080`. Sie können auch auf **↑ TXT-Datei wählen** klicken.
4. Wählen Sie links **Scan** und klicken Sie auf **Schnellstart**, falls der Bereich noch geschlossen ist.
5. Wählen Sie unter **Wofür brauchen Sie den Proxy?** **Meine Website** aus und geben Sie die Adresse einer Website ein, die Sie prüfen dürfen.
6. Klicken Sie auf **Suchen und prüfen**. Die Zeile darunter zählt die funktionierenden Proxys.
7. Klicken Sie auf **Kopieren**, um sie zu übernehmen, oder öffnen Sie **Ergebnisse**, um die Geschwindigkeit der einzelnen Proxys zu sehen.

![Die Seite Quellen: links offene Listen, rechts Ihre eigene Liste](../assets/screenshots/sources-dark.png)

## Wenn es nicht geklappt hat

- **Ihre Proxys brauchen einen Benutzernamen und ein Passwort.** Diese Liste kann sie nicht verwenden. Nutzen Sie [Mein eigener Proxy](own-proxy.de.md), um sich darüber zu verbinden, oder [Meine Proxys](../personal.md), um viele zu prüfen.
- **Die App hielt bei 20 an.** Geben Sie unter **Stoppen nach Funden** ein, wie viele Proxys in Ihrer Liste stehen.
- **Es wurde nichts gefunden.** Öffnen Sie **Ergebnisse** und wählen Sie **Fehlgeschlagen**, um die Gründe zu sehen. Haben die Zeilen kein Protokoll, aktivieren Sie unter **Quellen** **HTTP, SOCKS4 und SOCKS5 für Adressen ohne Protokoll versuchen**.
- **In der Liste stehen Adressen, die nicht von Ihnen sind.** Die App merkt sich, was sie früher gesammelt hat.
- **Es wurde nicht alles rechtzeitig geprüft.** Diese schnelle Prüfung endet nach drei Minuten. Für eine lange Liste verwenden Sie das vollständige Formular auf der Seite **Prüfen**. Das [Handbuch](../manual.en.md#check) erklärt es (auf Englisch).
