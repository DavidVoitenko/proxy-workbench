---
layout: guide
lang: de
title: "Ein Skript, einen KI-Agenten oder n8n anbinden"
description: "Holen Sie sich über eine lokale Adresse einen funktionierenden Proxy und wählen Sie den passenden Weg für alles Weitere."
entrance: proxies
order: 23
---

# Ein Skript, einen KI-Agenten oder n8n anbinden

[English](api-mcp-n8n.md)

Diese Seite ist für alle, die Skripte schreiben oder Abläufe automatisieren. Ihr Skript fragt die App auf Ihrem eigenen Computer und bekommt einen Proxy, der funktioniert. Nach außen wird nichts geöffnet.

[Suchen Sie zuerst kostenlose Proxys](find-free-proxies.de.md) oder [prüfen Sie Ihre eigene Liste](check-my-list.de.md). Kostenlose Proxys werden von Fremden betrieben. Schicken Sie darüber also keine Passwörter und keine privaten Daten.

**Diesen Knopf brauchen Sie: Kopieren**

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Gateway**.
2. Öffnen Sie **Weitere Einstellungen**. Suchen Sie unten auf der Seite die Zeile **API für Ihre Programme:** und klicken Sie auf **Kopieren**.
3. Fügen Sie die kopierte Adresse in Ihren Browser ein. Sie sehen einen Proxy, der funktioniert. Wenn Sie die Seite neu laden, bekommen Sie einen anderen.
4. Verwenden Sie dieselbe Adresse in Ihrem Skript:

   ```sh
   curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'
   ```

<!-- screenshot: ../assets/screenshots/open/api-line.png | alt: The line API for your programs with the button Copy -->

## Wenn Sie mehr brauchen

- **Prüfungen aus einem Programm starten und Ergebnisse lesen.** Schalten Sie oben **Erweiterter Modus** ein, öffnen Sie **API-Schlüssel** und klicken Sie auf **Ersten Schlüssel ausstellen**. Der geheime Schlüssel wird nur einmal angezeigt. Danach hilft Ihnen die [API-Anleitung](../automation/api.md) (auf Englisch).
- **Ein KI-Agent.** Ein lokaler MCP-Server sagt ihm, wie viele Proxys funktionieren und wie weit eine Prüfung ist. Er darf nur lesen, bis Sie ihm mehr erlauben. [MCP-Anleitung](../automation/mcp-status.md) (auf Englisch)
- **n8n.** Installieren Sie auf Ihrem eigenen n8n-Server den Community-Node `n8n-nodes-proxy-workbench`. [n8n-Anleitung](../automation/n8n.md) (auf Englisch)

## Wenn es nicht geklappt hat

- **Der Browser zeigt einen Fehler statt eines Proxys.** Vielleicht gibt es gerade keinen SOCKS5-Proxy. Ersetzen Sie in der Adresse `socks5` durch `all` oder suchen Sie noch einmal.
- **Der Browser kann die Adresse nicht öffnen.** Proxy Workbench muss auf demselben Computer laufen. Vergleichen Sie den Port mit dem in der App.
- **Die API antwortet mit 403.** Dem Schlüssel fehlt das nötige Recht. Stellen Sie einen anderen mit diesem Recht aus.
- **Sie verwenden Docker.** In einem Container steht `127.0.0.1` für den Container selbst. Lesen Sie die [Docker-Anleitung](../automation/docker.md) (auf Englisch).
- **Die Namen links sind anders.** Die Option **Erweiterter Modus** ist eingeschaltet. Klicken Sie oben darauf, um zur einfachen Ansicht zurückzukehren, die auf dieser Seite beschrieben wird.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
