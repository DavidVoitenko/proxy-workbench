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

Sie müssen Proxys nicht von Hand wechseln. Tragen Sie einmal eine Adresse in Ihr Programm ein. Jede neue Verbindung läuft über den nächsten Proxy, der funktioniert. Proxys, die nicht funktionieren, überspringt die App.

[Suchen Sie zuerst kostenlose Proxys](find-free-proxies.de.md) oder [prüfen Sie Ihre eigene Liste](check-my-list.de.md). Die App braucht mindestens einen funktionierenden Proxy.

**Diesen Knopf brauchen Sie: Adresse kopieren**

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Rotierendes Gateway**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../download-warnings.md#if-your-system-warns-about-a-download). Oben sehen Sie **Online** und eine Adresse, meistens `127.0.0.1:8899`.
2. Dort steht **Offline**? Klicken Sie auf **Rotierenden Proxy starten**.
3. Klicken Sie auf **Adresse kopieren**.
4. Öffnen Sie die Proxy-Einstellungen Ihres Programms und wählen Sie **SOCKS5** oder **HTTP**.
5. Geben Sie als Adresse `127.0.0.1` und als Port `8899` ein oder verwenden Sie die Werte aus der App. Fragt Ihr Programm nach einem Benutzernamen und Passwort, kopieren Sie beide von derselben Seite.
6. Öffnen Sie in diesem Programm eine beliebige Seite, die Ihre IP-Adresse anzeigt. Dort sollte nicht Ihre eigene Adresse stehen.

![Die Seite Rotierendes Gateway vor dem Start, mit dem Knopf Rotierenden Proxy starten](../assets/screenshots/gateway-dark.png)

Lassen Sie Proxy Workbench laufen, solange Ihr Programm arbeitet. Die Seite im Browser können Sie schließen. Die Adresse ist nur für diesen Computer erreichbar.

**Gut zu wissen.** Kostenlose Proxys werden von Fremden betrieben. Tragen Sie diese Adresse nicht in Ihren normalen Browser ein. Öffnen Sie darüber niemals Ihre E-Mails oder Bank.

## Wenn Sie mehr brauchen

- **Eine andere Adresse, wenn eine Website ablehnt, oder alle paar Minuten.** Siehe [Ausgang automatisch wechseln](../exit-rotation.md).
- **Eine Adresse, die eine Weile gleich bleibt.** Geben Sie einen Sitzungsnamen als Benutzernamen ein. Siehe das [Handbuch](../manual.en.md#gateway) (auf Englisch).
- **Einen Port pro Land oder Aufgabe.** Siehe [Gruppenports](../group-ports.md) (auf Englisch).
- **Auch eigene und kostenpflichtige Proxys.** Fügen Sie sie unter [Meine Proxys](../personal.md) hinzu und schalten Sie sie [in denselben Einstellungen](../exit-rotation.md) ein.

## Wenn es nicht geklappt hat

- **Bei „Proxys im Pool“ steht 0.** Im Moment funktioniert kein Proxy. Suchen oder prüfen Sie noch einmal.
- **Das Programm kann sich gar nicht verbinden.** Vergleichen Sie Adresse und Port mit den Angaben in der App. Versuchen Sie den anderen Typ, HTTP oder SOCKS5.
- **Manche Webseiten öffnen sich, andere nicht.** Ein Proxy, der eine Website öffnet, kann bei einer anderen gesperrt sein. Prüfen Sie die Proxys mit der Website, die Sie brauchen.
- **Ihr Programm ist ein Skript.** Sie finden fertige Beispiele für [mehrere Programmiersprachen](../clients-other-languages.md) (auf Englisch) oder können es [mit der API verbinden](api-mcp-n8n.de.md).
- **Sie möchten alles rückgängig machen.** Schalten Sie den Proxy in den Einstellungen Ihres Programms aus.
