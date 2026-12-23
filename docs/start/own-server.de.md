---
layout: guide
lang: de
title: "Einen eigenen Server einrichten"
description: "Mieten Sie einen kleinen Server im Ausland, und die App macht daraus Ihren privaten Weg nach draußen."
entrance: open
order: 8
---

# Einen eigenen Server einrichten

[English](own-server.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Sie brauchen eine neuere Version als 3.3.3.** Die Nummer steht ganz unten auf der Seite der App. Gibt es in der [Liste der Versionen](https://github.com/DavidVoitenko/proxy-workbench/releases) nichts Neueres, sind diese Knöpfe noch nicht in der App.
<!-- {% endcomment %} -->

Sie mieten einen kleinen Server in einem anderen Land, und die App richtet ihn ein. Sonst benutzt ihn niemand.

> **Das ist schwieriger als die anderen Anleitungen.** Sie geben zwei Befehle ein und bezahlen einen Hoster, also eine Firma, die Server vermietet. Sie haben noch nie ein Terminal geöffnet? Bitten Sie jemanden, der das kennt, sich zu Ihnen zu setzen.

**Diesen Knopf brauchen Sie: Server einrichten**

## So geht es

1. Öffnen Sie auf dem Mac das Terminal oder unter Windows die PowerShell. Geben Sie `ssh-keygen -t ed25519` ein und drücken Sie so oft Enter, bis keine Frage mehr kommt. So entsteht eine Schlüsseldatei, die das Passwort ersetzt. Wenn Sie gefragt werden, ob eine Datei überschrieben werden soll, geben Sie `n` ein: Sie haben dann schon eine.
2. Geben Sie `cat ~/.ssh/id_ed25519.pub` ein. Sie sehen eine Zeile, die mit `ssh-ed25519` beginnt. Kopieren Sie sie.
3. Bestellen Sie im Ausland den kleinsten Server mit **Debian** oder **Ubuntu**. Schauen Sie vorher auf den Monatspreis und klären Sie, ob die Firma Ihre Karte annimmt. Bezahlen Sie monatlich, nicht für ein ganzes Jahr. Fügen Sie die Zeile dort ein, wo bei der Bestellung nach einem SSH-Schlüssel gefragt wird.
4. Wählen Sie in Proxy Workbench **Offenes Internet**, dann unten **Mehr** und **Eigener Server**.
5. Fügen Sie die Adresse des neuen Servers bei **Serveradresse** ein. Geben Sie bei **SSH-Schlüsseldatei auf diesem Computer** `~/.ssh/id_ed25519` ein.
6. Geben Sie bei **Website zur Tarnung** eine große ausländische Website ein, die sich bei Ihnen öffnet. Außenstehende sehen dann diese Website statt Ihres Servers.
7. Klicken Sie auf **Anzeigen, was sich ändert**. Sie sehen eine Liste der Änderungen und den Fingerabdruck des Servers.
8. Vergleichen Sie den Fingerabdruck mit dem auf der Website des Hosters. Er weicht ab? Dann hören Sie hier auf.
9. Klicken Sie auf **Server einrichten** und warten Sie auf **Fertig**.
10. Klicken Sie oben auf **Verbinden**.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Die Liste der Änderungen auf dem Server und sein Fingerabdruck -->

- Die Datei `id_ed25519` öffnet Ihren Server. Schicken Sie sie niemandem.
- Der Hoster weiß, wer für den Server bezahlt.
- Eine Adresse kann später gesperrt werden, und niemand kann Ihnen versprechen, dass das nicht passiert.

## Wenn es nicht geklappt hat

- **„Der Zugriff auf den Server ist gescheitert.“** Prüfen Sie die Adresse. Manche Hoster verwenden statt `root` einen anderen Namen, zum Beispiel `ubuntu`: Geben Sie ihn bei **Benutzer** ein.
- **Sie haben nur ein Passwort bekommen.** Öffnen Sie auf der Website des Hosters die Konsole des Servers und melden Sie sich an. Führen Sie diesen Befehl aus und setzen Sie statt `LINE` Ihre Zeile aus Schritt 2 ein: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Die Website des Hosters zeigt keinen Fingerabdruck.** Führen Sie in derselben Konsole `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` aus.
- **„Diese Website eignet sich nicht zur Tarnung.“** Geben Sie eine andere große Website ein.
- **Es hat funktioniert und dann aufgehört.** Klicken Sie auf **Server prüfen**. Wenn der Server funktioniert, ist vielleicht seine Adresse gesperrt: Bitten Sie den Hoster um eine andere.
- **Sie brauchen ihn nicht mehr.** Klicken Sie auf **Vom Server entfernen**. Löschen Sie danach den Server auf der Website des Hosters, sonst zahlen Sie weiter.

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
