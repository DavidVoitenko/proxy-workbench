---
layout: guide
lang: de
title: "Wie sicher ist das?"
description: "Wer sieht, welche Websites Sie öffnen, was über den Server eines Fremden in Ordnung ist und was nicht und was Sie tun können, wenn Sie bereits ein Passwort eingegeben haben."
entrance: open
order: 4
---

# Wie sicher ist das?

[English](is-it-safe.md)

Ein Server von einem Fremden ist für Websites und Videos in Ordnung. Nutzen Sie ihn nicht für Passwörter, Ihre Bank, die Arbeit oder Dokumente.

Die kostenlosen Server und Proxys werden von Fremden betrieben. Wir kennen sie nicht und können nicht für sie bürgen. Die App übernimmt ihre Adressen aus offenen Listen im Internet. Niemand weiß, warum jemand einen Server für alle geöffnet hat. Ein Proxy kann auch versehentlich offen sein.

## Wer sieht was

<!-- who-sees -->

| Weg | Wer sieht, welche Websites Sie öffnen | Geeignet für | Nicht geeignet für |
| --- | --- | --- | --- |
| **Kostenloser Server** | Der Betreiber, ein Fremder. Er sieht auch Ihre Adresse. | Websites und Videos ohne Anmeldung | Passwörter, Ihre Bank, Arbeit, Dokumente, Torrents |
| **Kostenloser Proxy** | Der Betreiber, ein Fremder, der auch Ihre Adresse sieht. Außerdem Ihr Internetanbieter: Die Verbindung zu einem Proxy ist meist nicht verschlüsselt. | Öffentliche Seiten und um zu sehen, wie eine Website aus einem anderen Land aussieht | Passwörter, Ihre Bank, Arbeit, Dokumente, Torrents |
| **Kostenpflichtiger Proxy oder VPN** | Der Anbieter; er sieht auch Ihre Adresse und weiß meist, wer bezahlt hat. Bei einem Proxy ohne Verschlüsselung sieht es auch Ihr Internetanbieter. | Alles, was Sie dem Anbieter anvertrauen würden | Ihre Bank und Dokumente, solange Sie dem Anbieter nicht sicher vertrauen |
| [**Ihr eigener Server**](own-server.de.md) | Das Hosting-Unternehmen sieht, wohin der Datenverkehr des Servers geht, und weiß meist, wer bezahlt. Keine Fremden. | Konten, E-Mail und alltägliche Dinge. Eine Bank kann die Serveradresse ablehnen. | Mit Fremden teilen: Was sie tun, sieht so aus, als hätten Sie es getan |
| **Ohne Server** | Wie immer Ihr Internetanbieter. | Alles, was Sie im normalen Internet tun, auch Bankgeschäfte | Ihre Adresse verbergen: Websites sehen sie |

Ein Schlüssel, den jemand in einem Chat oder Kanal für alle veröffentlicht, gehört ebenfalls zu einem kostenlosen Server: Ein Fremder betreibt ihn. Die App kann so einen Schlüssel nicht von Ihrem eigenen unterscheiden und behandelt ihn wie Ihren.

Ein kostenloser WARP-Schlüssel ist anders: Dort übernimmt das Unternehmen Cloudflare die Rolle des Betreibers und sieht ebenfalls Ihre Adresse.

Warum keine Torrents? Alle, die dieselbe Datei teilen, sehen die Serveradresse, und der Betreiber bekommt die Beschwerden. Außerdem kann ein Torrent-Programm die Verbindung umgehen und Ihre eigene Adresse zeigen.

## Was Sie schützt

- **Verschlüsselung von Websites: `https://`.** Damit sieht der Serverbetreiber den Namen der Website, aber nicht, was Sie lesen oder eingeben. Eine Seite, die der Browser als „Nicht sicher“ kennzeichnet, kann gelesen und verändert werden. Warnt der Browser vor dem Zertifikat, schließen Sie die Seite.
- **Zertifikatsprüfung.** Vor dem Verbinden öffnet die App über den Server eine echte Website und prüft ihr Zertifikat. Ein Server, der es austauscht, wird nicht verwendet.
- **Seiten ohne Verschlüsselung.** Über die gefundenen kostenlosen Server und Proxys lässt die App keine gewöhnlichen `http://`-Seiten zu: Der Betreiber könnte sie lesen und verändern. Auf dem Handy können Sie sie bis zum Trennen der Verbindung erlauben: **Mehr → Für Fortgeschrittene → Was gerade geschützt wird**. Über einen selbst hinzugefügten Schlüssel öffnen sie sich.
- **Zwei Server.** Die Verbindung kann nacheinander über zwei Server laufen. Der erste sieht Ihre Adresse, aber nicht die Websites. Der zweite sieht die Websites, aber nicht Ihre Adresse. Es ist langsamer. Es hilft nicht, wenn beide derselben Person gehören oder der zweite ein Proxy ohne Verschlüsselung ist. Es gibt auch **Abgeschirmt**, am Computer unter **Alle Wege und Einstellungen → Schutz: normal, abgeschirmt oder doppelt**, auf Android unter **Mehr → Schutz**: einen Server mit Cloudflare WARP dahinter, sodass der Serverbetreiber Ihre Websites nicht sieht und Cloudflare Ihre Adresse nicht sieht. [Mehr dazu](../vpn/double-protection.md)

## Was die App nicht kann

- Herausfinden, wer einen kostenlosen Server betreibt und was dort aufgezeichnet wird. Eine Prüfung zeigt, dass der Server funktioniert, nicht, dass Sie ihm vertrauen können.
- Jede Website prüfen. Ein Server kann eine ungeprüfte Seite fälschen. Dann warnt nur der Browser.
- Einen Proxy schützen, den Sie in ein anderes Programm kopiert haben. Dort funktionieren diese Prüfungen nicht.
- Sie vor einer Website verbergen, bei der Sie angemeldet sind.
- Sie vor einem Virus in einer Datei oder einer gefälschten Website schützen.
- Vor Ihrem Internetanbieter verbergen, dass Sie ein VPN nutzen.

## Wenn Sie bereits etwas über den Server eines Fremden eingegeben haben

1. Trennen Sie die Verbindung. Erledigen Sie den Rest über Ihr normales Internet. Öffnet sich die Website dort nicht, verwenden Sie Ihren eigenen Server oder ein VPN, dem Sie vertrauen.
2. Ändern Sie das Passwort auf dieser Website und überall dort, wo Sie dasselbe Passwort verwenden.
3. Schalten Sie die Anmeldung in zwei Schritten ein: mit Passwort und einem Code.
4. Melden Sie in den Kontoeinstellungen alle anderen Geräte ab.
5. Ging es um eine Bank- oder Kreditkarte? Rufen Sie Ihre Bank unter der Nummer auf der Karte an.

War die Adresse der Website korrekt und hat der Browser weder „Nicht sicher“ angezeigt noch gewarnt, hat wahrscheinlich niemand das Passwort gesehen. Ändern sollten Sie es trotzdem.

## Was in Ihrer Verantwortung liegt

- **Das Gesetz.** Die Gesetze zu VPNs und Proxys sind von Land zu Land verschieden. Informieren Sie sich über die Regeln bei Ihnen. Sie sind für die Nutzung der App verantwortlich ([Ist ein VPN dort legal, wo Sie leben?](is-vpn-legal.de.md)).
- **Bei der Arbeit.** Kommerzielle und interne Nutzung ist unter unseren Lizenzen erlaubt; fragen Sie zuerst Ihre IT-Administration ([Darf ich Proxy Workbench bei der Arbeit nutzen?](use-at-work.de.md)).
- **Kein Konto und keine Werbung.** Die App braucht keine Registrierung, Werbung oder Ausweisdokumente ([VPN ohne Registrierung, Werbung oder Ausweis](no-account-no-ads.de.md)).
- **Server anderer Menschen.** Keine Angriffe, kein Spam, kein unbefugter Zugriff und keine riesigen Downloads über diese Server. Andere nutzen sie ebenfalls.
- **Keine Gewährleistung.** Die App ist kostenlos und wird laut ihren Lizenzen ohne Gewährleistung bereitgestellt: [für den Computer](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) und [für Android](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE). Diese Seite ist keine Rechtsberatung. [Nutzungsbedingungen](../terms.md)

## Wo Sie das in der App finden

- **Am Computer:** **Internet → Alle Wege und Einstellungen → Wie sicher ist das?** Denselben Link finden Sie in der Frage vor den kostenlosen Servern und unter der Proxy-Liste.
- **Auf einem Android-Handy:** **Mehr → Hilfe → Wie sicher ist das?**

## Wenn ein VPN auf Ihrem Handy Sie gefährdet

Öffnen Sie auf Android **Mehr → Eine unauffällige App**:

- **Symbol und Name auf dem Startbildschirm.** Wählen Sie **Rechner**, **Notizen**, **Wetter** oder **Uhr** für den Startbildschirm und Android TV. Hinweise werden neutral und bleiben auf dem Sperrbildschirm verborgen. Auch die Schaltfläche in den Schnelleinstellungen und das Startbildschirm-Widget bleiben neutral. Sie können beide auch entfernen. Android zeigt weiterhin den echten Namen in den Android-Einstellungen, das VPN-Symbol in der Statusleiste während der Verbindung und den erforderlichen Android-Hinweis.
- **App-Sperre.** Lassen Sie beim Öffnen der App den Fingerabdruck, das Gesicht, die PIN oder das Muster Ihres Handys abfragen, sofort oder nachdem die App 1 oder 5 Minuten im Hintergrund war. Seiten erscheinen nie in der Liste der zuletzt verwendeten Apps. Die Verbindung, die Schaltfläche in den Schnelleinstellungen und die Hinweisschaltflächen funktionieren weiter, damit Sie die Verbindung jederzeit ausschalten können.
- **Alles löschen.** Nach einer Bestätigung werden alle gespeicherten Verbindungen, Einstellungen, Listen und Protokolle vom Handy gelöscht und die App geschlossen, wie direkt nach der Installation.

Sie wissen nicht genau, was Sie brauchen? [Was wählen: Proxy, VPN, Tor oder DNS](vpn-proxy-tor-dns.de.md). Möchten Sie ein VPN loswerden? [Schalten Sie es aus oder entfernen Sie es](turn-off-vpn.de.md), und [kündigen Sie die Zahlung](cancel-vpn-subscription.de.md).

Möchten Sie ganz ohne Fremde auskommen? Nutzen Sie [einen Proxy oder ein VPN von jemandem, dem Sie vertrauen](i-have-a-key.de.md), oder richten Sie [Ihren eigenen Server](own-server.de.md) ein. Welche Adressen die App selbst abfragt, steht unter [Datenschutz](../privacy.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
