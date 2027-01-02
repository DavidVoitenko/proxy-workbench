---
layout: guide
lang: de
title: "Einen eigenen Server einrichten"
description: "Mieten Sie einen kleinen Server. Die App richtet darauf ein VPN ein, das nur Sie nutzen."
entrance: expert
order: 31
---

# Einen eigenen Server einrichten

[English](own-server.md)

Für Fortgeschrittene. Sie mieten einen kleinen Server in einem anderen Land. Die App richtet ihn ein. Niemand sonst nutzt ihn, und die ganze Geschwindigkeit steht Ihnen zur Verfügung.

> **Das ist schwieriger als die anderen Anleitungen.** Sie geben zwei Befehle ein und bezahlen einen Hosting-Anbieter, also eine Firma, die Server vermietet. Haben Sie noch nie ein Terminal geöffnet? Bitten Sie jemanden, der sich damit auskennt, sich neben Sie zu setzen.

**Diesen Knopf brauchen Sie: Server einrichten**

## Mieten Sie zuerst den Server

1. Öffnen Sie auf dem Mac das Terminal, unter Windows PowerShell. Geben Sie `ssh-keygen -t ed25519` ein und drücken Sie Enter, bis keine Fragen mehr kommen. So erstellen Sie eine Datei, mit der Sie den Server statt mit einem Passwort öffnen. Werden Sie gefragt, ob eine Datei überschrieben werden soll, geben Sie `n` ein: Sie haben bereits eine.
2. Geben Sie `cat ~/.ssh/id_ed25519.pub` ein. Es erscheint eine Zeile, die mit `ssh-ed25519` beginnt. Kopieren Sie sie.
3. Bestellen Sie einen möglichst kleinen Server im Ausland mit **Debian** oder **Ubuntu**. Prüfen Sie zuerst den Monatspreis und zahlen Sie monatlich, nicht jährlich. Fügen Sie die Zeile dort ein, wo bei der Bestellung nach einem SSH-Schlüssel gefragt wird.

## Lassen Sie dann die App den Server einrichten

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Klicken Sie auf **Alle Wege und Einstellungen**, dann auf **Für Fortgeschrittene** und **Eigenen Server einrichten**.
3. Fügen Sie die Adresse des neuen Servers bei **Serveradresse** ein. Geben Sie bei **SSH-Schlüsseldatei auf diesem Computer** `~/.ssh/id_ed25519` ein.
4. Geben Sie bei **Website zur Tarnung** die Adresse einer großen ausländischen Website ein, die bei Ihnen erreichbar ist. Außenstehende sehen dann diese Seite statt Ihres Servers.
5. Klicken Sie auf **Anzeigen, was sich ändert**. Vergleichen Sie den Fingerabdruck mit dem auf der Hosting-Seite. Sind sie unterschiedlich? Brechen Sie hier ab.
6. Klicken Sie auf **Server einrichten** und warten Sie, bis **Fertig** erscheint.
7. Klicken Sie auf **Verbinden**.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Die Liste der Serveränderungen mit dem Fingerabdruck -->

**Gut zu wissen.** Der Hosting-Anbieter weiß, wer bezahlt. Eine Adresse kann später gesperrt werden. Mit der Datei `id_ed25519` öffnen Sie Ihren Server. Schicken Sie sie niemals jemandem.

## Drei Zugänge auf einem Server

Wählen Sie diese Installation statt des Knopfs oben, wenn Sie Ersatzzugänge für einen Computer und ein Android-Handy möchten. Auf einer Adresse laufen VLESS Reality mit ML-KEM-768- und X25519-Schlüsselaustausch, Hysteria 2 mit Salamander-Tarnung und AmneziaWG. Ein Wechsel zwischen den Zugängen hilft nicht, wenn die gesamte Adresse gesperrt ist.

Öffnen Sie auf Ihrem Computer den Quellcode-Ordner von Proxy Workbench. Sie brauchen Python 3.11 oder neuer mit den Paketen aus `requirements.txt`, OpenSSH sowie die Go-Version aus `native/android-vpn/engine/go.mod`. Go wird nur für die Installation benötigt. Der Server braucht Debian oder Ubuntu, einen x86-64- oder ARM64-Prozessor, Python 3, systemd sowie nftables oder iptables.

Öffnen Sie im Fenster 4.6 **Eigenen Server einrichten**. Wählen Sie unter **Installationsart** den Eintrag **Eigener Server mit drei Zugängen**. Fehlen Go oder die Quellcode-Dateien, wählen Sie **Standardinstallation wählen**.

1. Füllen Sie die Felder wie oben aus. Klicken Sie auf **Anzeigen, was sich ändert**. Bei getrenntem VPN prüft die App die Website zur Tarnung direkt und fragt den Serverschlüssel ab, wenn Sie das Feld leer gelassen haben.
2. Prüfen Sie die Ports, Programme und den SSH-Fingerabdruck. Stimmt der Fingerabdruck mit dem in Ihrer Hosting-Verwaltung überein, bestätigen Sie die Änderungen und klicken Sie auf **Drei Zugänge einrichten**. Die App wartet vor der Anmeldung auf Ihre Bestätigung.
3. Klicken Sie für den Computer auf **Drei Schlüssel kopieren** und fügen Sie die Zeile in das Schlüsselfeld ein. Scannen Sie auf dem Handy dessen QR-Code. Klicken Sie auf **Schlüssel ausblenden**. Beide Sätze bleiben in dem auf dem Bildschirm angezeigten Ordner gespeichert.

### Über das Terminal

Ersetzen Sie `SERVER` durch die Serveradresse und `COVER` durch den Namen einer Website zur Tarnung ohne `https://`. Führen Sie diesen Befehl auf Ihrem Computer aus.

```sh
python3 -m proxy_workbench.unblock.servers.strong install SERVER --cover COVER
```

1. Vergleichen Sie den SSH-Fingerabdruck mit dem in Ihrer Hosting-Verwaltung. Stimmt er überein, geben Sie `yes` ein. Die Standardwerte sind `root`, Port 22 und `~/.ssh/id_ed25519`. Um sie zu ändern, hängen Sie bei jedem Befehl `--user ubuntu`, `--ssh-port 2222` oder `--identity PATH` mit Ihren eigenen Werten an. Der Benutzer braucht Administratorrechte ohne Passwortabfrage.
2. Prüfen Sie die Änderungen. Die Standardports sind 443 für TCP und UDP sowie 51820 für UDP. Für andere Ports nutzen Sie `--port` und `--awg-port`. Das Programm passt die Server-Firewall an. Hat Ihr Hosting-Anbieter eine eigene Firewall, öffnen Sie dieselben Ports auch dort. Geben Sie zum Installieren `yes` ein. Der Computer lädt fehlende Go-Module herunter, und der Server holt Mihomo von GitHub. Beide Dienste laufen unter einem eigenen Konto namens `pwb-strong`.
3. Öffnen Sie den angezeigten Ordner. Fügen Sie die gesamte Zeile aus `computer.txt` in das Schlüsselfeld unter **Internet** ein. Für den automatischen Wechsel wählen Sie **Der erste funktionierende der Reihe nach**. Öffnen Sie auf Android den QR-Scanner in Workbench VPN und scannen Sie `phone.svg` von Ihrem Computerbildschirm. Prüfen Sie, ob drei Einträge vorhanden sind, und lassen Sie die automatische Auswahl eingeschaltet. Enthält Ihre Liste bereits andere Server, kann die App auch diese auswählen.
4. Jedes Gerät bekommt einen eigenen Satz. Die zugehörigen `.txt`- und `.svg`-Dateien geben denselben Zugang. Behandeln Sie sie wie Passwörter und bewahren Sie sie nicht in freigegebenen Ordnern auf.

### Ports, Website zur Tarnung und Schlüssel ändern

Wählen Sie zwei neue freie Ports und ersetzen Sie `NEW-COVER` durch einen anderen Website-Namen.

```sh
python3 -m proxy_workbench.unblock.servers.strong rotate SERVER --cover NEW-COVER --port 8443 --awg-port 51821
```

Die bisherigen Zugänge bleiben geöffnet. Fügen Sie die neuen Sätze auf beiden Geräten hinzu und testen Sie die neuen Zugänge einzeln. Alte Schlüssel bleiben gültig, bis Sie sie abschalten. Wählen Sie dann einen Befehl.

- Um die alten Zugänge abzuschalten und die neuen zu behalten, führen Sie `python3 -m proxy_workbench.unblock.servers.strong finish SERVER` aus.
- Um nur die bisherigen Zugänge zu behalten, führen Sie `python3 -m proxy_workbench.unblock.servers.strong rollback SERVER` aus.

### Updates und Entfernung

Automatische Updates sind ausgeschaltet. Führen Sie `python3 -m proxy_workbench.unblock.servers.strong updates-on SERVER` aus, damit täglich in der Projektliste auf GitHub nach einem neuen Mihomo gesucht wird. Der Server prüft die SHA-256-Prüfsummen von Archiv und Programm und kontrolliert die Konfiguration. Der Neustart kann laufende Reality- und Hysteria-2-Verbindungen unterbrechen. Öffnet der neue Kern die Ports nicht, wird die vorherige Version wiederhergestellt. Bei einer Neuinstallation wird AmneziaWG getrennt neu erstellt. Zum Ausschalten der Updates führen Sie `python3 -m proxy_workbench.unblock.servers.strong updates-off SERVER` aus.

Führen Sie `python3 -m proxy_workbench.unblock.servers.strong remove SERVER` aus, um Dienste, Timer, Dateien, Firewall-Regeln und Konto dieser Installation vom Server zu entfernen. Löschen Sie alte Einträge und Dateien auf Ihren Geräten und schließen Sie die Ports, die Sie in der Hosting-Verwaltung geöffnet haben. Die Hosting-Kosten laufen weiter, bis Sie den Server kündigen.

## Wenn es nicht geklappt hat

- **„Server konnte nicht verwendet werden.“** Prüfen Sie die Adresse. Manche Anbieter verwenden statt `root` einen anderen Namen, zum Beispiel `ubuntu`. Tragen Sie ihn bei **Benutzer** ein.
- **Sie haben nur ein Passwort bekommen.** Öffnen Sie auf der Hosting-Seite die Serverkonsole und melden Sie sich an. Führen Sie diesen Befehl aus und ersetzen Sie `LINE` durch Ihre Zeile: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Die Hosting-Seite zeigt keinen Fingerabdruck.** Führen Sie in derselben Konsole `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` aus.
- **„Diese Website eignet sich nicht zur Tarnung.“** Geben Sie eine andere große Website ein.
- **Es ging erst und dann nicht mehr.** Klicken Sie auf **Server prüfen**. Wenn er funktioniert, ist vielleicht seine Adresse gesperrt. Fragen Sie den Hosting-Anbieter nach einer anderen.
- **Sie brauchen den Server nicht mehr.** Klicken Sie auf **Vom Server entfernen**. Löschen Sie danach den Server auf der Hosting-Seite, sonst bezahlen Sie weiter.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
