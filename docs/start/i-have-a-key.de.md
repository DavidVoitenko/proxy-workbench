---
layout: guide
lang: de
title: "Ich habe einen Schlüssel: So verbinde ich mich"
description: "Fügen Sie den Schlüssel ein, den Sie bekommen haben, klicken Sie auf einen Knopf und öffnen Sie gesperrte Webseiten."
entrance: open
order: 2
---

# Ich habe einen Schlüssel: So verbinde ich mich

[English](i-have-a-key.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Sie brauchen eine neuere Version als 3.3.3.** Die Nummer steht ganz unten auf der Seite der App. Gibt es in der [Liste der Versionen](https://github.com/DavidVoitenko/proxy-workbench/releases) nichts Neueres, sind diese Knöpfe noch nicht in der App.
<!-- {% endcomment %} -->

Ein Schlüssel ist eine Zeile Text. Mit ihr kann Ihr Computer einen Server in einem anderen Land benutzen. Gesperrte Webseiten öffnen sich dann über diesen Server. Einen Schlüssel bekommen Sie von einem VPN-Dienst, von Bekannten oder von [Ihrem eigenen Server](own-server.de.md).

**Diesen Knopf brauchen Sie: Verbinden**

## So geht es

1. Öffnen Sie Proxy Workbench und wählen Sie links **Offenes Internet**. Klicken Sie beim ersten Mal auf **Gesperrte Webseiten öffnen**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../download-warnings.md#if-your-system-warns-about-a-download) (auf Englisch).
2. Kopieren Sie den ganzen Schlüssel, vom ersten bis zum letzten Zeichen. Er beginnt mit `vless://`, `ss://`, `trojan://` oder etwas Ähnlichem.
3. Fügen Sie ihn in das große Feld ein und klicken Sie auf **Schlüssel hinzufügen**. Ein großer grüner Knopf erscheint. Auch ein Proxy geht, so wie der Verkäufer ihn geschrieben hat: `Adresse:Port:Login:Passwort`, eine Tabelle oder Zeilen wie „Login: …“.
4. Klicken Sie auf diesen Knopf. Darauf steht **Verbinden**. Beim ersten Mal steht dort **Laden und verbinden**: Die App lädt einen Teil nach, der ihr noch fehlt, etwa 20 MB. Das ist normal.
5. Warten Sie, bis dort **Verbunden. Webseiten lassen sich öffnen** steht.
6. Öffnen Sie die Website, die sich vorher nicht öffnen ließ.

<!-- screenshot: ../assets/screenshots/open/key-connected.png | alt: Die App meldet: Verbunden. Webseiten lassen sich öffnen -->

**Fertig? Klicken Sie immer auf „Trennen“.** Solange Sie verbunden sind, ändert die App die Netzwerkeinstellungen des Computers. Ist nach einem Absturz oder Stromausfall das Internet weg, starten Sie die App: Sie stellt die Einstellungen wieder her. Wenn Sie **Einstellungen wiederherstellen** sehen, klicken Sie darauf. Fotografieren Sie diesen Absatz: Ohne Internet können Sie ihn nicht öffnen. App geschlossen, ohne zu trennen? Beim nächsten Start verbindet sie sich von selbst.

> Der Betreiber des Servers kann sehen, welche Webseiten Sie öffnen. Verwenden Sie nur Schlüssel von Menschen und Diensten, denen Sie vertrauen.
>
> Dieses Projekt verkauft und verschickt keine Schlüssel. Niemand braucht einen Code aus einer SMS oder das Passwort für Ihr Online-Banking, um Ihnen einen Schlüssel zu geben. Wer danach fragt, ist ein Betrüger.

## Wenn es nicht geklappt hat

- **Sie haben einen Link bekommen, der mit `https://` beginnt.** Wenn Sie ihn als Schlüssel bekommen haben, ist es ein Abo: Fügen Sie ihn genauso ein, er bringt gleich mehrere Schlüssel mit. Die Adresse einer gewöhnlichen Website passt hier nicht.
- **„Das sieht nicht wie ein Schlüssel aus.“** Ein Teil der Zeile fehlt. Kopieren Sie sie noch einmal.
- **„Kein Schlüssel hat geantwortet.“** Der Server ist ausgeschaltet oder gesperrt. Bitten Sie um einen anderen Schlüssel oder [finden Sie heraus, was das Netz sperrt](site-does-not-open.de.md).
- **„Die Komponente für die Verbindung wurde nicht geladen.“** Sie kommt von GitHub, und Ihr Netz sperrt GitHub vielleicht. Versuchen Sie es in einem anderen Netz, zum Beispiel mit dem mobilen Internet Ihres Handys.
- **Der Mac fragt nach Ihrem Passwort.** Manche Macs tun das, bevor sich ihre Netzwerkeinstellungen ändern. Das Fenster gehört zum System, und die App sieht das Passwort nicht.
- **Die Seite einer Bank oder Behörde lässt sich nicht öffnen.** Klicken Sie auf **Trennen** und verbinden Sie sich erst wieder, wenn Sie dort fertig sind. Damit das beim nächsten Mal nicht nötig ist, öffnen Sie **Schlüssel und Einstellungen** und dann **Welche Webseiten über die Verbindung laufen**. Wählen Sie **Alle außer**, geben Sie die Website ein und klicken Sie auf **Speichern**.
- **Ein einzelnes Programm öffnet immer noch nichts.** Das Wort „Verbunden“ gilt für Browser und die meisten Programme. Manche beachten die Einstellungen des Computers nicht und gehen wie bisher am Schlüssel vorbei ins Internet. Öffnen Sie **Details** und tragen Sie die **Lokale Adresse** von dort in die Proxy-Einstellungen dieses Programms ein.

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
