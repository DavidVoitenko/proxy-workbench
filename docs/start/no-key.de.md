---
layout: guide
lang: de
title: "Ich habe keinen Schlüssel und keinen Server"
description: "Öffnen Sie eine gesperrte Website kostenlos, ohne Schlüssel, ohne Server und ohne Konto."
entrance: open
order: 3
---

# Ich habe keinen Schlüssel und keinen Server

[English](no-key.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Sie brauchen eine neuere Version als 3.3.3.** Die Nummer steht ganz unten auf der Seite der App. Gibt es in der [Liste der Versionen](https://github.com/DavidVoitenko/proxy-workbench/releases) nichts Neueres, sind diese Knöpfe noch nicht in der App.
<!-- {% endcomment %} -->

Die App versucht, die Website direkt zu öffnen, ohne Schlüssel und ohne einen fremden Server. Das kostet nichts. Bei manchen Sperren hilft es, bei anderen nicht. Sie müssen es also ausprobieren.

**Diesen Knopf brauchen Sie: Weg suchen**

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Offenes Internet**. Klicken Sie beim ersten Mal auf **Gesperrte Webseiten öffnen**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../download-warnings.md#if-your-system-warns-about-a-download) (auf Englisch).
2. Klicken Sie auf **Ich habe keinen Schlüssel**. Eine Liste mit Wegen öffnet sich.
3. Klicken Sie auf **Website ohne Server öffnen** und geben Sie die Adresse der Website ein.
4. Klicken Sie auf **Weg suchen**. Die App probiert mehrere Wege nacheinander aus. Wenn einer klappt, sehen Sie eine Meldung, die mit **Eingeschaltet.** beginnt. Darin stehen Zahlen, die Sie nicht brauchen.
5. Klicken Sie unter der Meldung auf **Für Browser und die meisten Programme nutzen**. Beim ersten Mal lädt die App einen Teil nach, der ihr noch fehlt, etwa 20 MB.
6. Warten Sie, bis dort **Verbunden. Webseiten lassen sich öffnen** steht, und öffnen Sie dann die Website.

<!-- screenshot: ../assets/screenshots/open/no-key-found.png | alt: Ein Weg für die Website ist gefunden, zu sehen ist der Knopf „Für Browser und die meisten Programme nutzen“ -->

Sie brauchen noch eine Website? Wiederholen Sie dafür die Schritte 3 bis 5. Alle anderen Webseiten öffnen sich direkt, wie bisher. Wenn Sie fertig sind, klicken Sie auf **Trennen**.

**Was das nicht verbirgt.** Webseiten sehen weiterhin Ihre IP-Adresse, und Ihr Internetanbieter sieht, welche Webseiten Sie besuchen. Eine IP-Adresse ist die Nummer Ihres Anschlusses. Sie verrät den Anbieter und ungefähr die Stadt, aber nicht Ihre Straße.

*Für Neugierige:* Viele Sperren erkennen eine Website an ihrem Namen. Die App schickt den Namen in Stücken, und manche Filter übersehen ihn dann.

## Wenn es nicht geklappt hat

**„Für diese Website hat kein Weg funktioniert“** bedeutet, dass Sie den Server von jemand anderem brauchen. Probieren Sie diese Möglichkeiten der Reihe nach aus.

- **Tor.** Kostenlos, privat und langsam. Sie brauchen den Tor Browser von [torproject.org](https://www.torproject.org/). Diese Website ist gesperrt? Schicken Sie das Wort `windows` oder `osx` an gettor@torproject.org, dann schickt Ihnen das Tor-Projekt automatisch Links zurück. Gehen Sie dann wieder in die App, öffnen Sie in derselben Liste **Tor** und klicken Sie auf **Einschalten**. Sobald dort steht, dass Tor läuft, klicken Sie oben auf den großen Knopf **Verbinden**. Ihr Internetanbieter merkt vielleicht, dass Sie Tor benutzen, aber nicht, welche Webseiten Sie öffnen.
- **Kostenloser Cloudflare-WARP-Schlüssel.** Sie finden ihn unten auf der Seite unter **Mehr**. Lesen Sie die Bedingungen, setzen Sie das Häkchen und klicken Sie auf **Schlüssel holen**, dann auf **Verbinden**. Netze, die VPNs sperren, sperren oft auch ihn.
- **Freunde oder Verwandte im Ausland.** Sie können [ihr Internet mit Ihnen teilen](help-relatives.de.md).
- **[Ein eigener Server](own-server.de.md).** Er kostet Geld, aber sonst benutzt ihn niemand.
- **Öffentliche Server.** Das ist die letzte Möglichkeit, denn Fremde betreiben sie. Der Betreiber sieht, welche Webseiten Sie öffnen. Geben Sie darüber nie Passwörter ein und öffnen Sie darüber nie die Seite Ihrer Bank.

Wenn sich nur Banken und Behörden öffnen, lesen Sie [Nur wenige erlaubte Webseiten lassen sich öffnen](allowed-sites-only.de.md).

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
