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

**Diesen Knopf brauchen Sie: Suchen**

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Quellen**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Deaktivieren Sie **Alle öffentlichen Listen**. Jetzt fügt die App nichts aus offenen Listen hinzu.
3. Öffnen Sie **Weitere Einstellungen**. Fügen Sie Ihre Proxys unter **Eigene Liste hinzufügen** ein, einen pro Zeile. Sie sehen etwa so aus: `203.0.113.5:8080` oder `socks5://203.0.113.5:1080`. Sie können auch auf **↑ TXT-Datei wählen** klicken.
4. Wählen Sie links **Prüfen**.
5. Geben Sie die Adresse einer Website ein, die Sie prüfen dürfen.
6. Klicken Sie auf **Suchen**. Die Zeile darunter zählt die funktionierenden Proxys.
7. Klicken Sie auf **Alle kopieren**, um sie zu übernehmen, oder wählen Sie links **Proxys**, um die Geschwindigkeit der einzelnen Proxys zu sehen.

![Die Seite Quellen: öffentliche Listen in Gruppen, jede mit einem Schalter](../assets/screenshots/open/sources.webp)

## Proxys, die Websites fälschen

Manche kostenlosen Proxys zeigen statt der echten Website eine gefälschte Kopie, um mitzulesen, was Sie eingeben. Die App sucht selbst danach: Sie fragt jeden Proxy, der Ihre Website geöffnet hat, nach den Zertifikaten zweier bekannter Websites. Ein Proxy mit falschen Zertifikaten landet unter **Fehlgeschlagen** mit dem Grund „Fälscht Websites: zeigt ein falsches Zertifikat“. Nutzen Sie ihn nicht, auch nicht für Websites ohne Passwort.

## Wenn es nicht geklappt hat

- **Ihre Proxys brauchen einen Benutzernamen und ein Passwort.** Diese Liste kann sie nicht verwenden. Nutzen Sie [Mein eigener Proxy](own-proxy.de.md), um sich darüber zu verbinden, oder [Meine Proxys](../proxies/personal.md), um viele zu prüfen.
- **Die App hielt bei 20 an.** Öffnen Sie auf der Seite **Prüfen** den Bereich **Weitere Einstellungen** und geben Sie unter **Stoppen nach Treffern** ein, wie viele Proxys in Ihrer Liste stehen.
- **Es wurde nichts gefunden.** Wählen Sie links **Proxys**, öffnen Sie **Weitere Einstellungen** und wählen Sie **Fehlgeschlagen**, um die Gründe zu sehen. Haben die Zeilen kein Protokoll, öffnen Sie unter **Quellen** den Bereich **Weitere Einstellungen** und aktivieren Sie **Für Adressen ohne Protokoll HTTP, SOCKS4 und SOCKS5 ausprobieren**.
- **In der Liste stehen Adressen, die nicht von Ihnen sind.** Die App merkt sich, was sie früher gesammelt hat.
- **Es wurde nicht alles rechtzeitig geprüft.** Diese schnelle Prüfung endet nach drei Minuten. Für eine lange Liste verwenden Sie das vollständige Formular unter **Weitere Einstellungen** auf der Seite **Prüfen**. Das [Handbuch](../program/manual.en.md#check) erklärt es (auf Englisch).
- **Die Namen links sind anders.** Die Option **Erweiterter Modus** ist eingeschaltet. Klicken Sie oben darauf, um zur einfachen Ansicht zurückzukehren, die auf dieser Seite beschrieben wird.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
