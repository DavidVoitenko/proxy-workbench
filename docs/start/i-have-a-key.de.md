---
layout: guide
lang: de
title: "Meinen eigenen Server oder Proxy nutzen"
description: "Fügen Sie den Link Ihres VPN-Anbieters, einer vertrauten Person oder Ihres eigenen Servers ein und verbinden Sie sich."
entrance: expert
order: 30
---

# Meinen eigenen Server oder Proxy nutzen

[English](i-have-a-key.md)

Das ist freiwillig: Die App findet auch ohne Ihre Angaben kostenlose Server. Ein eigener Server ist zuverlässiger und sicherer, weil Sie wissen, wer ihn betreibt.

Sie erhalten eine Textzeile von einem VPN-Anbieter, einer vertrauten Person oder von [Ihrem eigenen Server](own-server.de.md). Sie beginnt mit `vless://`, `ss://`, `trojan://` oder etwas Ähnlichem. Manche nennen sie einen Schlüssel. Ein Link, der mit `https://` beginnt, kann mehrere Server auf einmal enthalten.

**Die Taste, die Sie brauchen: Hinzufügen und verbinden**

## So geht es

1. Kopieren Sie die ganze Zeile, vom ersten bis zum letzten Zeichen.
2. Öffnen Sie Proxy Workbench und wählen Sie links **Offenes Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../download-warnings.md#if-your-system-warns-about-a-download).
3. Drücken Sie **Mein eigener Server oder Proxy**. Ein großes Eingabefeld wird geöffnet.
4. Fügen Sie die Zeile ein. Die App teilt Ihnen mit, was sie erkannt hat.
5. Drücken Sie **Hinzufügen und verbinden**. Beim ersten Mal lädt die App außerdem einen fehlenden eigenen Bestandteil herunter. Er ist etwa 20 MB groß.
6. Sobald **Verbunden** angezeigt wird, öffnen Sie die Webseite, die vorher nicht erreichbar war.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Das Eingabefeld mit einem eingefügten Link und der Taste Hinzufügen und verbinden" width="440">

**Gut zu wissen.** Der Betreiber des Servers sieht, welche Webseiten Sie öffnen. Nutzen Sie Links deshalb nur von Menschen und Diensten, denen Sie vertrauen. Dieses Projekt verkauft nichts. Niemand braucht einen SMS-Code oder Ihr Bankpasswort, um Ihnen einen Link zu geben. Wer danach fragt, ist ein Betrüger.

## Mehrere Server

- Sie können beliebig viele einfügen. Die App nimmt den schnellsten und wechselt, wenn einer ausfällt.
- Ihre eigenen Server werden immer vor kostenlosen verwendet.
- Bei einem kostenpflichtigen VPN wird angezeigt, wie viel Datenvolumen übrig ist und wann es endet, sofern der Anbieter diese Angaben übermittelt.
- Möchten Sie die Server auf ein Handy übertragen? Siehe [Android](phone-android.de.md) und [iPhone](phone-iphone.de.md).

## Wenn es nicht funktioniert

- **Die App erkennt die Zeile nicht.** Ein Teil fehlt. Kopieren Sie sie noch einmal.
- **Sie haben eine Datei oder ein Bild mit einem quadratischen Code erhalten.** Tippen Sie auf dem Handy auf die Taste zum Scannen. Am Computer bitten Sie um den Link als Text.
- **Kein Server hat geantwortet.** Der Server ist ausgeschaltet oder wird hier blockiert. Bitten Sie den Anbieter oder die vertraute Person um einen anderen Link.
- **Der Server lehnt Sie ab.** Der Link ist abgelaufen oder nicht bezahlt. Bitten Sie um einen neuen.
- **Sie haben einen Proxy mit Benutzername und Passwort.** Siehe [Mein eigener Proxy](own-proxy.de.md).
