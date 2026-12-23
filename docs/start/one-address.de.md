---
layout: guide
lang: de
title: "Eine Adresse für mein Programm"
description: "Tragen Sie in Ihrem Programm eine einzige Adresse ein. Die Proxys dahinter wechselt die App."
entrance: proxies
order: 14
---

# Eine Adresse für mein Programm

[English](one-address.md)

Sie müssen Proxys nicht von Hand wechseln. Tragen Sie in Ihrem Programm eine einzige Adresse ein, und das nur einmal. Jede neue Verbindung geht über den nächsten Proxy, der funktioniert. Proxys, die versagen, überspringt die App.

[Suchen Sie zuerst kostenlose Proxys](find-free-proxies.de.md) oder [prüfen Sie Ihre eigene Liste](check-my-list.de.md): Die App braucht mindestens einen, der funktioniert.

> **Tragen Sie diese Adresse nicht in den Browser ein, den Sie jeden Tag benutzen.** Kostenlose Proxys werden von Fremden betrieben. Öffnen Sie darüber nie Ihre E-Mails, die Seite Ihrer Bank oder die Seiten von Behörden.

**Diesen Knopf brauchen Sie: Adresse kopieren**

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Rotierendes Gateway**. Oben sehen Sie **Online** und eine Adresse, meistens `127.0.0.1:8899`.
2. Dort steht **Offline**? Klicken Sie auf **Rotierenden Proxy starten**.
3. Klicken Sie auf **Adresse kopieren**.
4. Öffnen Sie die Proxy-Einstellungen Ihres Programms. Wählen Sie den Typ **SOCKS5** oder **HTTP**. Tragen Sie `127.0.0.1` als Adresse und `8899` als Port ein oder das, was die App anzeigt.
5. Öffnen Sie in diesem Programm eine beliebige Seite, die Ihre IP-Adresse anzeigt. Dort sollte nicht Ihre eigene stehen.

![Die Seite „Rotierendes Gateway“ vor dem Start, mit dem Knopf „Rotierenden Proxy starten“](../assets/screenshots/gateway-dark.png)

Lassen Sie Proxy Workbench laufen, solange Ihr Programm arbeitet. Die Seite im Browser dürfen Sie schließen. Die Adresse ist nur für diesen Computer offen.

## Wenn es nicht geklappt hat

- **Bei „Proxys im Pool“ steht 0.** Im Moment funktioniert kein Proxy. Suchen oder prüfen Sie noch einmal.
- **Das Programm kann sich gar nicht verbinden.** Vergleichen Sie Adresse und Port mit denen in der App. Versuchen Sie den anderen Typ, HTTP oder SOCKS5.
- **Manche Webseiten öffnen sich, andere nicht.** Ein Proxy, der die eine Website öffnet, kann bei einer anderen gesperrt sein. Prüfen Sie die Proxys mit der Website, die Sie brauchen.
- **Ihr Programm ist ein Skript.** Sehen Sie sich fertige Beispiele für [mehrere Programmiersprachen](../clients-other-languages.md) (auf Englisch) an oder [binden Sie es an die API an](api-mcp-n8n.de.md).
- **Sie möchten es rückgängig machen.** Schalten Sie den Proxy in den Einstellungen Ihres Programms aus.

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
