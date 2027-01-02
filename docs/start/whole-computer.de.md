---
layout: guide
lang: de
title: "Festlegen, was durch das VPN läuft"
description: "Der ganze Computer oder nur der Browser, alle Websites oder nur einige."
entrance: open
order: 8
---

# Festlegen, was durch das VPN läuft

[English](whole-computer.md)

Zu Beginn läuft das VPN für den Browser und die meisten Programme. Manche Programme nutzen es nicht und gehen wie gewohnt ins Internet. Mit einem Schalter nehmen Sie alle Programme mit.

**Der Schalter, den Sie brauchen: Ganzer Computer**

## Ganzer Computer

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Klicken Sie auf **Verbinden** und warten Sie, bis **Sie sind verbunden** angezeigt wird.
3. Klicken Sie auf **Alle Wege und Einstellungen** und schalten Sie **Ganzer Computer** ein. Sehen Sie **Eingeschaltet, ohne Server** und keinen solchen Schalter? Die App arbeitet gerade ohne Server. Klicken Sie auf **Über einen Server verbinden** und schalten Sie dann **Ganzer Computer** ein. Wenn Sie immer einen Server nutzen möchten, klicken Sie auf **Alle Wege und Einstellungen → Wählen, welche Seiten über die Verbindung gehen**, aktivieren Sie **Meine Adresse immer verbergen**, klicken Sie auf **Speichern** und verbinden Sie sich erneut.
4. Das System fragt nach Ihrer Zustimmung. Geben Sie auf einem Mac oder unter Linux Ihr Passwort ein oder klicken Sie unter Windows auf **Ja**. Wenn Ihr Windows-Konto keine Administratorrechte hat, fragt Windows nach dem Passwort eines Administrators dieses Computers. Ohne diese Zustimmung funktioniert das VPN trotzdem für den Browser. Das Fenster gehört zum System; die App sieht Ihr Passwort nicht.
5. Warten Sie, bis unter dem Schalter **Alle Browser und Apps** steht.

![Der Schalter Ganzer Computer ist eingeschaltet. Darunter steht Alle Browser und Apps.](../assets/screenshots/open/whole-computer.de.webp)

Solange der Schalter eingeschaltet ist, nutzt die App nur Wege über einen Server. Schalten Sie ihn aus, läuft das VPN wieder nur für den Browser und die meisten Programme. Es wird nichts im System installiert. Deshalb fragt das System nach einem Neustart der App erneut nach Ihrer Zustimmung.

## Nur bestimmte Websites

1. Klicken Sie auf **Alle Wege und Einstellungen** und dann auf **Wählen, welche Seiten über die Verbindung gehen**.
2. Wählen Sie eine der drei Möglichkeiten:
   - **Alle**.
   - **Nur Webseiten aus meiner Liste**. Alle anderen werden direkt geöffnet, ohne VPN.
   - **Alle außer**. Das eignet sich für Ihre Bank und andere Websites, die ein VPN ablehnen.
3. Geben Sie die Websites ein, eine pro Zeile.
4. Klicken Sie auf **Speichern**.

Websites, die direkt geöffnet werden, sehen immer Ihre eigene Adresse.

Wählen Sie unter **Fertige Website-Regeln** Pakete aus, prüfen Sie, welche Websites direkt geöffnet werden, und speichern Sie. Websites außerhalb des VPN sehen Ihre IP-Adresse. Stimmen Sie nur zu, wenn Sie das möchten. Ihre eigenen Regeln haben Vorrang. Heben Sie die Auswahl der Pakete auf und speichern Sie, wenn nur Ihre eigenen Regeln gelten sollen.

## Nur bestimmte Programme

Unter Windows und Linux können Sie wählen, wie die Programmliste arbeitet:

1. Klicken Sie auf **Alle Wege und Einstellungen** und dann auf **Wählen, welche Seiten über die Verbindung gehen**.
2. Wählen Sie unter **Programme** eine der zwei Möglichkeiten:
   - **Diese Programme ohne VPN**. Sie gehen direkt ins Internet, während alles andere das VPN nutzt.
   - **Nur diese Programme über das VPN**. Alles andere geht direkt ins Netz, auch das DNS.
3. Fügen Sie die Programme mit **Programm auswählen** hinzu. Startet ein Programm ein anderes, zum Beispiel einen Game-Launcher oder ein Hilfsprogramm, fügen Sie diese Datei ebenfalls hinzu.
4. Aktivieren Sie für **Nur diese Programme über das VPN** auch **Ganzer Computer, alle Programme (VPN)** und klicken Sie auf **Speichern**. Ein Systemproxy kann Programme nicht unterscheiden.

Wenn **Nur diese Programme über das VPN** eingeschaltet ist und kein Server antwortet, verlieren nur die aufgelisteten Programme die Verbindung. Lassen Sie **Offline bleiben, wenn die Verbindung abbricht** aktiviert: Dann gehen sie auch während eines VPN-Neustarts nicht direkt ins Internet. Ein Browser, der von Hand auf den lokalen Port der App eingestellt ist, nutzt in diesem Modus ebenfalls das VPN. Bei einer leeren Liste bleibt **Verbinden** inaktiv, bis Sie ein Programm hinzufügen.

Unter macOS meldet das System der App nicht zuverlässig, welches Programm eine Verbindung geöffnet hat. Deshalb ist diese Auswahl dort ausgeblendet. Nutzen Sie stattdessen die Website-Listen oben.

Übergeben Sie in der Befehlszeile `--device` und einen oder mehrere `--only-app`-Pfade:

```sh
proxy-workbench unblock up --device --only-app /usr/lib/firefox/firefox
```

## Wenn das VPN ausfällt

Damit Websites Ihre echte Adresse nicht sehen, wenn das VPN abbricht, öffnen Sie **Alle Wege und Einstellungen → Wählen, welche Seiten über die Verbindung gehen**, aktivieren Sie **Offline bleiben, wenn die Verbindung abbricht** und klicken Sie auf **Speichern**. Websites im Browser warten dann, bis das VPN wieder funktioniert. Programme, die das VPN ignorieren, gehen weiterhin daran vorbei: Schalten Sie für sie auch **Ganzer Computer** ein. Wenn Sie die App beenden oder auf **Trennen** klicken, endet dieser Schutz.

## Wenn es nicht funktioniert

- **Sie haben das Systemfenster geschlossen.** Schalten Sie den Schalter wieder ein und stimmen Sie zu.
- **Sie nutzen einen Computer Ihrer Firma oder Schule.** Möglicherweise ist das nicht erlaubt. Lassen Sie den Schalter aus; der Browser funktioniert auch ohne ihn.
- **Ein anderes VPN ist eingeschaltet.** Schalten Sie es zuerst aus.
- **Unter Linux wird der Schalter nicht angezeigt.** Die Desktopumgebung braucht `pkexec`. Installieren Sie das Paket `polkit` (auf manchen Systemen `pkexec`) und starten Sie die App erneut.
- **Eine Website lässt sich nicht öffnen.** Fügen Sie sie zu **Alle außer** hinzu.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
