---
layout: guide
lang: de
title: "Eine Adresse für mein Programm"
description: "Tragen Sie eine Adresse in Ihr Programm ein. Die App wechselt die Proxys dahinter für Sie."
entrance: proxies
order: 22
---

# Eine Adresse für mein Programm

[English](one-address.md)

Diese Anleitung ist für ein Programm mit eigenen Proxy-Einstellungen. Für Websites im Browser ist es einfacher, [einen Knopf zu drücken](connect.de.md). Proxy Workbench gibt Ihnen eine einzige Adresse. Tragen Sie sie einmal ein: Jede neue Verbindung läuft über den nächsten funktionierenden Proxy, nicht funktionierende Proxys werden übersprungen.

[Suchen Sie zuerst kostenlose Proxys](find-free-proxies.de.md) oder [prüfen Sie Ihre eigene Liste](check-my-list.de.md). Die App braucht mindestens einen funktionierenden Proxy.

**Diesen Knopf brauchen Sie: Kopieren**

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Gateway**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download). Oben sehen Sie **Eingeschaltet** und darunter eine Adresse, meistens `127.0.0.1:8899`.
2. Dort steht **Ausgeschaltet**? Legen Sie den Schalter daneben um.
3. Klicken Sie neben der Adresse auf **Kopieren**.
4. Öffnen Sie die Proxy-Einstellungen Ihres Programms und wählen Sie **SOCKS5** oder **HTTP**. Meistens funktionieren beide.
5. Hat Ihr Programm nur ein Feld für alles? Fügen Sie dort ein, was Sie in Schritt 3 kopiert haben. Benutzername und Passwort sind darin bereits enthalten. Hat es mehrere Felder? Geben Sie als Adresse `127.0.0.1` und als Port `8899` ein oder verwenden Sie die Werte aus der App. Kopieren Sie Benutzername und Passwort von derselben Seite. Ohne diese Angaben funktioniert die Adresse nicht.
6. Öffnen Sie in diesem Programm eine beliebige Seite, die Ihre IP-Adresse anzeigt. Dort sollte nicht Ihre eigene Adresse stehen.

![Die Seite mit der Adresse für Ihre Programme](../assets/screenshots/open/gateway.webp)

Lassen Sie Proxy Workbench laufen, solange Ihr Programm arbeitet. Die Seite im Browser können Sie schließen. Die Adresse ist nur für diesen Computer erreichbar. Das Passwort bleibt auch nach einem Neustart gleich, Sie müssen es also nur einmal eingeben. Kennt es jemand anderes? Klicken Sie daneben auf **Neues Passwort** und geben Sie das neue Passwort in Ihrem Programm ein.

**Gut zu wissen.** Kostenlose Proxys werden von Fremden betrieben. Tragen Sie diese Adresse nicht in Ihren normalen Browser ein. Öffnen Sie darüber niemals Ihre E-Mails oder Ihr Online-Banking.

## Wenn Sie mehr brauchen

- **Bei Fehlern, alle paar Minuten oder auf Wunsch sofort eine andere Adresse.** Siehe [Ausgang automatisch wechseln](../gateway/exit-rotation.md).
- **Eine Adresse, die eine Weile gleich bleibt.** Geben Sie einen Sitzungsnamen als Benutzernamen ein. Siehe das [Handbuch](../program/manual.en.md#gateway) (auf Englisch).
- **Einen Port pro Land oder Aufgabe.** Siehe [Gruppenports](../gateway/group-ports.md) (auf Englisch).
- **Auch eigene und kostenpflichtige Proxys.** Fügen Sie sie unter [Meine Proxys](../proxies/personal.md) hinzu und schalten Sie sie [in denselben Einstellungen](../gateway/exit-rotation.md) ein.

## Wenn es nicht geklappt hat

- **Bei „Proxys im Pool“ steht 0.** Das sehen Sie unter **Weitere Einstellungen**. Im Moment funktioniert kein Proxy. Suchen oder prüfen Sie noch einmal.
- **Das Programm kann sich gar nicht verbinden.** Vergleichen Sie Adresse, Port, Benutzername und Passwort mit den Angaben in der App und prüfen Sie, ob **Gateway** eingeschaltet ist. Versuchen Sie den anderen Typ, HTTP oder SOCKS5.
- **Manche Websites öffnen sich, andere nicht.** Ein Proxy, der eine Website öffnet, kann bei einer anderen gesperrt sein. Prüfen Sie die Proxys mit der Website, die Sie brauchen.
- **Ihr Programm ist ein Skript.** Sie finden fertige Beispiele für [mehrere Programmiersprachen](../automation/clients-other-languages.md) (auf Englisch) oder können es [mit der API verbinden](api-mcp-n8n.de.md).
- **Die Namen links sind anders.** **Erweiterter Modus** ist eingeschaltet. Klicken Sie oben darauf, um zur einfachen Ansicht dieser Anleitung zurückzukehren.
- **Sie möchten alles rückgängig machen.** Schalten Sie den Proxy in den Einstellungen Ihres Programms aus.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
