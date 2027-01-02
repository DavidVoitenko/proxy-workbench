---
layout: guide
lang: de
title: "Ein sicheres eigenes VPN: Was kaufen und wo?"
description: "Welchen Server Sie nehmen, was er kostet, wie Sie bezahlen und was danach zu tun ist. Preise der Anbieter mit Datum und Links."
entrance: expert
order: 29
---

# Ein sicheres eigenes VPN: Was kaufen und wo?

[English](buy-own-vpn.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Sie brauchen eine Version neuer als 3.3.3.** Die Nummer steht unten auf der App-Seite. Gibt es in der [Liste der Veröffentlichungen](https://github.com/DavidVoitenko/proxy-workbench/releases) keine neuere Version, sind diese Knöpfe noch nicht in der App.
<!-- {% endcomment %} -->

Sie mieten einen kleinen Server. Proxy Workbench macht daraus ein VPN nur für Sie. Die Miete kostet etwa 2 bis 7 Dollar oder Euro im Monat, die App selbst ist kostenlos. Auf Ihrem Computer brauchen Sie kein Terminal. Vielleicht müssen Sie ein oder zwei fertige Befehle in die Serverkonsole auf der Website des Hosters kopieren.

**Diesen Knopf brauchen Sie: Sicheres VPN mit eigenem Server**. Sie finden ihn auf der Seite **Werkzeuge** und unter **Internet → Alle Wege und Einstellungen**.

## Brauchen Sie das?

| | Kostenlose Server | Eigener Server | Fertiges kostenpflichtiges VPN |
| --- | --- | --- | --- |
| Preis | 0 | etwa 2–7 $ oder 2–7 € im Monat | beim Anbieter nachsehen |
| Einrichtung | ein Knopf | Bestellung bei einem Hoster und drei Schritte in der App | meist dessen App und ein Konto |
| Wer sieht, welche Websites Sie öffnen | der Betreiber des Servers, ein Fremder | das Hosting-Unternehmen sieht, zu welchen Adressen sich der Server verbindet | das Unternehmen; was es aufzeichnet, erfahren Sie nur aus dessen Angaben |
| Wer nutzt die Adresse noch? | alle | nur Sie und die Personen, denen Sie einen Schlüssel gegeben haben | andere Kunden |
| Wie viele Länder? | viele, aber nicht immer | eines pro Server | meist viele |
| Was kann passieren? | Der Server kann jederzeit verschwinden. | Die Adresse wird gesperrt und Sie brauchen eine neue. | Websites erkennen die geteilte Adresse und lehnen sie ab. |

Noch unsicher? Probieren Sie zuerst den kostenlosen Knopf **Verbinden**. Kostenlose Server sind nicht für Passwörter, Bankgeschäfte oder die Arbeit gedacht. Dafür brauchen Sie einen eigenen Server oder einen Anbieter, dem Sie vertrauen.

Ein eigener Server macht Sie nicht unsichtbar. Das Hosting-Unternehmen weiß, wer bezahlt. Eine Website, bei der Sie sich anmelden, weiß, wer Sie sind. Die Adresse bleibt immer gleich und gehört nur Ihnen. Websites können Sie daran erkennen.

## Was Sie kaufen sollten

Das heißt VPS oder „virtueller Server“. Wählen Sie bei der Bestellung:

- **Arbeitsspeicher:** 1 GB reicht, 512 MB genügen auch. Mehr zu bezahlen ist unnötig.
- **System:** einfaches Ubuntu oder Debian. Nehmen Sie kein System mit vorinstallierten Programmen wie WordPress, LEMP oder Plesk. Deren Webserver belegt den Port, den das VPN braucht. Bei Amazon Lightsail heißt der Tab **OS Only**.
- **Adresse:** eine eigene IPv4-Adresse. Die günstigsten Tarife bieten manchmal nur IPv6. Das passt nicht.
- **Datenverkehr:** 500 GB im Monat reichen meist für eine Person. HD-Videos brauchen einige Gigabyte pro Stunde. Manche Anbieter rechnen empfangene und gesendete Daten zusammen. Dann bleiben von 1 TB nur 500 GB für Sie. Erkundigen Sie sich, was nach Erreichen des Limits passiert: Manche drosseln den Server, andere berechnen Aufpreise. Bei Amazon Lightsail kostet jedes zusätzliche Gigabyte ab 0,09 $. 100 GB kosten dort mehr als der Server selbst.
- **Laufzeit:** stundenweise oder für einen Monat. Zahlen Sie nicht gleich für ein ganzes Jahr.
- **SSH-Schlüssel:** Kopieren Sie die Zeile aus der App. Der Knopf **Schlüssel für den Server erstellen** erstellt sie.

Sie brauchen keine Verwaltungsoberfläche, Sicherungskopien, Lizenzen oder eine zweite Adresse.

## In welchem Land?

- **Je näher, desto schneller.** Ein Nachbarland ist meist besser als ein anderer Kontinent.
- **Die benötigten Websites müssen dort erreichbar sein.** KI- und Videodienste funktionieren nicht in jedem Land.
- **Möchten Sie Ihr Land verbergen?** Nehmen Sie einen Server in einem anderen Land.
- **Die Gesetze unterscheiden sich.** Prüfen Sie, was an Ihrem Wohnort und am Standort des Servers erlaubt ist. Für das, was über Ihren Server geschieht, sind Sie verantwortlich.

Manche Websites, manchmal auch Banken, erkennen Adressen von Rechenzentren und lehnen sie ab, selbst wenn der Server nur Ihnen gehört. Mieten Sie deshalb zuerst für eine Stunde oder einen Monat und öffnen Sie die benötigten Websites.

## Wie Sie bezahlen und wonach gefragt wird

- Die meisten Anbieter nehmen Karten und PayPal. Kryptowährungen akzeptieren nicht alle.
- Im Ausland kann Ihre Bankkarte abgelehnt werden. Prüfen Sie vor der Eingabe Ihrer Daten, welche Zahlungsmittel auf der Website des Anbieters stehen.
- Virtuelle und Prepaid-Karten werden manchmal abgelehnt.
- Neue Kunden müssen vielleicht eine Telefonnummer bestätigen oder ein Dokument vorzeigen. Geben Sie Ihre echten Daten an: Eine Bestellung mit fremden oder erfundenen Daten kann storniert werden.
- Schalten Sie VPN und Proxy bei der Bestellung aus. Manche Anbieter verlangen das.

## Günstig ausprobieren

1. Wählen Sie stundenweise Abrechnung. Ein Server für einen Abend kostet nur wenige Cent.
2. Richten Sie ihn ein und öffnen Sie die benötigten Websites.
3. Passt es nicht? **Löschen** Sie den Server auf der Website des Hosters. Ein ausgeschalteter Server kostet weiterhin Geld.

Keine stundenweise Abrechnung? Prüfen Sie, ob es eine Rückerstattung gibt, und nehmen Sie einen Monat.

## Serveranbieter

**Wir erhalten kein Geld dafür und empfehlen niemanden besonders.** Die Links sind normale Links und bringen uns nichts ein. Die Anbieter stehen alphabetisch sortiert in der Liste.

In der Tabelle stehen bekannte Anbieter, die am Prüftag alle diese Bedingungen erfüllten:

- Der Preis steht auf der eigenen Website und ist ohne Konto sichtbar.
- Es gibt einen Tarif für höchstens 7 $ oder 7 € im Monat vor Steuern, mit mindestens 512 MB Arbeitsspeicher, Ubuntu oder Debian und einer eigenen IPv4-Adresse.
- Das ist der Preis für einen Monat, ohne Bindung für ein ganzes Jahr.
- Auf der Website sind die Zahlungsmittel genannt.

Ein Anbieter fehlt in der Tabelle? Das bedeutet nicht, dass er schlecht ist. Wir haben die Websites gelesen und bei diesen Anbietern nichts gekauft.

<!-- sellers: day -->

Am 23. Dezember 2026 haben wir die Preise und Regeln auf den Websites der Anbieter geprüft. Sie können sich geändert haben. Schauen Sie vor der Zahlung auf der Website des Anbieters nach.

<!-- /sellers: day -->

<!-- sellers: servers -->

| Anbieter | Kleinster passender Tarif | Standorte | Zahlungsmittel | Was wird verlangt? | Günstig testen |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu), USA [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 GB: 1 GB Arbeitsspeicher, 1 TB Datenverkehr. **5 $** im Monat, 0,0075 $ pro Stunde | USA, Kanada, 7 Länder in Europa, Indien, Indonesien, Japan, Singapur, Australien, Brasilien | Karten, PayPal, Google Pay | Telefonnummer; Code kommt per SMS | Stundenweise. Restguthaben wird auf Anfrage erstattet: vollständig bei Kontoschließung innerhalb der ersten 7 Tage, danach abzüglich 5 $ |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/), USA [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux, 512 MB: 512 MB Arbeitsspeicher, 1 TB Datenverkehr, ein- und ausgehend zusammen. **5 $** im Monat, 0,0067 $ pro Stunde. Beim Tarif für 3,50 $ fehlt IPv4 | USA, Kanada, 6 Länder in Europa, 8 Orte in Asien und Australien, Brasilien | Die meisten Kreditkarten | Telefonnummer mit Code, Adresse, Zahlungsmittel | Stundenweise. AWS verspricht Neukunden bis zu 200 $ Guthaben |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/), Deutschland [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4: 8 GB Arbeitsspeicher, kein festes Datenlimit, „Fair Use“. **6,40 €** im Monat. Dazu einmalig 2 € bei Zahlung für einen Monat; Steuern hängen vom Land ab | Europa, Amerika, Asien, Australien | Karten, PayPal. In Euro auch Überweisung und Skrill. Keine Kryptowährungen | Auf den gelesenen Seiten nicht gefunden | Privatpersonen können innerhalb von 14 Tagen widerrufen |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets), USA [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB: 512 MB Arbeitsspeicher, 500 GB Datenverkehr. **4 $** im Monat, 0,00595 $ pro Stunde | USA, Kanada, Niederlande, Deutschland, Großbritannien, Indien, Singapur, Australien | Karten, PayPal, Google Pay, Apple Pay, Alipay; Stablecoins nicht für alle. Keine virtuellen oder Prepaid-Karten | Zahlungsmittel. Bei PayPal eine Testzahlung über 5 $ | Abrechnung sekundengenau. Keine Rückerstattung |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/), Deutschland [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02: 1 GB Arbeitsspeicher, 20 TB Datenverkehr, in Singapur 500 GB. **5,49 €** im Monat, 0,0088 € pro Stunde. Mit IPv4, ohne MwSt., in Finnland. In Deutschland 6,49 €, in Singapur 7,99 €. Die Tarife der Reihe Cost-Optimized waren an diesem Tag als „nicht verfügbar“ gekennzeichnet | Deutschland, Finnland, Singapur; USA teurer | Karten, PayPal, SEPA-Lastschrift, Überweisung. Kein Apple Pay, keine Kryptowährungen | Möglicherweise Reisepass oder Ausweis oder Vorauszahlung mit eigener Karte. Anmeldung ohne VPN verlangt | Stundenweise |
| [IONOS](https://www.ionos.com/servers/vps-usa), Deutschland [2](https://www.ionos.com/servers/vps) | VPS S+: 2 GB Arbeitsspeicher, unbegrenzter Datenverkehr. **6 $** im Monat. Auf der US-Website; Steuern können hinzukommen | USA, Großbritannien, Deutschland, Spanien | Visa, Mastercard, American Express, Discover, PayPal (US-Website) | Auf den gelesenen Seiten nicht gefunden | 30 Tage Geld-zurück-Garantie. Jederzeit kündbar |
| [Kamatera](https://www.kamatera.com/pricing/), USA und Israel [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 GB: 1 GB Arbeitsspeicher, 5 TB Datenverkehr. **4 $** im Monat | USA, Kanada, 7 Länder in Europa, Israel, Hongkong, Japan, Singapur, Australien | Karten auf den Namen des Inhabers. PayPal nach erster Zahlung mit Karte | Karte mit Prüfung durch die Bank (3-D Secure). Ohne Prüfung 10 $ Einzahlung | 30 Tage kostenlos für einen Server, bis zu 1 TB Datenverkehr; Karte erforderlich. Vorher löschen, sonst beginnt die Zahlung automatisch. Der laufende Monat wird nicht erstattet |
| [LunaNode](https://www.lunanode.com/pricing), Kanada [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s: 1 GB Arbeitsspeicher, 1 TB Datenverkehr. **3,50 $** im Monat, 0,00486 $ pro Stunde | Kanada (Toronto) | Karten, PayPal, Bitcoin | Anmeldung ohne VPN oder Proxy verlangt. Ein eigenes VPN ist erlaubt, ein öffentliches nicht | Stundenweise, im Voraus bezahlt. Restguthaben wird auf Anfrage erstattet |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/), Frankreich [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1: 4 GB Arbeitsspeicher, unbegrenzter Datenverkehr, in Asien 500 GB. **4,49 €** im Monat bei monatlicher Zahlung ohne MwSt. in Irland. Die 3,81 € auf der Website gelten bei 12 Monaten Bindung (Link 6 ist die öffentliche Preisliste). An diesem Tag war der Tarif ausverkauft | Europa, USA, Indien, Singapur, Australien | Karten, PayPal | Bestellung wird möglicherweise manuell geprüft; eventuell werden Dokumente verlangt | Privatpersonen können innerhalb von 14 Tagen widerrufen; genutzte Tage werden berechnet |
| [Vultr](https://www.vultr.com/pricing/), USA [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 GB: 1 GB Arbeitsspeicher, 1 TB Datenverkehr. **5 $** im Monat, 0,007 $ pro Stunde. 512 MB mit IPv4 kosten 3,50 $, aber nur in der Nähe von New York. Beim Tarif für 2,50 $ fehlt IPv4. Die Zahlen stammen aus der öffentlichen Tarifliste (Link 2); die Preisseite ließ sich bei uns nicht öffnen | 31 Städte auf sechs Kontinenten | Karten, PayPal, Alipay, UnionPay, Kryptowährungen über BitPay | E-Mail-Adresse und Zahlungsmittel | Stundenweise. Keine Rückerstattung |
| [Webdock](https://webdock.io/en/pricing), Dänemark [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential: 2 GB Arbeitsspeicher, 1 TB ausgehender Datenverkehr. **2,15 €** im Monat | Dänemark | Karten, PayPal | Auf den gelesenen Seiten nicht gefunden | Kürzeste Laufzeit: ein Monat. Keine Rückerstattung |

<!-- /sellers: servers -->

Die Zahlen neben den Namen führen zu den anderen Seiten, auf denen wir diese Angaben gelesen haben.

**Der Benutzername.** Die App fragt danach. Auf den Websites der Anbieter steht:

<!-- sellers: logins -->

- Amazon Lightsail: `ubuntu` oder `admin` (Debian)
- Contabo: `root`
- DigitalOcean: `root`
- Hetzner: `root`. Die Konsole auf der Website fragt nach einem Passwort: **Rescue → Reset Root Password** erstellt eines.
- LunaNode: `ubuntu` oder `debian`
- OVHcloud: `ubuntu` oder `debian`
- Vultr: `root`
- Webdock: Auf einem leeren Server erstellen Sie den Benutzer selbst im Bedienfeld (**Shell Users**). Geben Sie ihm den Schlüssel und schalten Sie **Passwordless Sudo** ein. `admin` gibt es nur bei Systemen mit Webserver. Diese sind ungeeignet.

<!-- /sellers: logins -->

Bei den anderen Anbietern sehen Sie im Schreiben zum Server nach. Meist ist es `root`.

## Anzeichen für einen unseriösen Anbieter

- Der Preis liegt weit unter allen Anbietern in der Tabelle oder lautet „lebenslang für eine einmalige Zahlung“.
- Auf der Website fehlen der Firmenname, eine Anschrift und Rückgaberegeln.
- Der Anbieter verlangt nur Kryptowährungen oder eine Überweisung an eine Privatperson.
- Der Anbieter verspricht „vollständige Anonymität“, „alles erlaubt“ oder „nie gesperrt“.
- Er verkauft einen fertigen Schlüssel oder einen „eingerichteten VPN-Server“ statt eines leeren Servers. Der Anbieter behält den Zugang.
- Er fragt nach dem Passwort Ihrer E-Mail oder nach Ihrer Schlüsseldatei. Ein seriöser Hoster braucht nur die Zeile, die mit `ssh-ed25519` beginnt.

## Nach dem Kauf: drei Schritte

1. **Kaufen.** Öffnen Sie in der App **Alle Wege und Einstellungen → Sicheres VPN mit eigenem Server** und klicken Sie auf **Schlüssel für den Server erstellen**. Kopieren Sie die Zeile in das Feld „SSH key“ bei der Bestellung. Ist der Server schon da oder gibt es das Feld nicht? Kopieren Sie den Befehl und fügen Sie ihn in die Serverkonsole auf der Hoster-Website ein.
2. **Adresse eintragen.** Sie sieht etwa so aus: `203.0.113.5`. Sie steht im Hoster-Bedienfeld oder im Schreiben. Prüfen Sie den Benutzernamen.
3. **Einrichten.** Die App zeigt, was am Server geändert wird, sowie dessen Fingerabdruck. Vergleichen Sie ihn mit dem Fingerabdruck auf der Hoster-Website. Ist er dort nicht zu finden? Daneben steht ein Befehl, der ihn in der Serverkonsole anzeigt. Stimmen die Werte überein? Klicken Sie auf **Server einrichten** und dann auf **Verbinden**.

Handy: Klicken Sie nach der Einrichtung auf **Code auf dem Smartphone anzeigen** und richten Sie die Kamera darauf. Mehr dazu: [Android](phone-android.de.md), [iPhone](phone-iphone.de.md).

## Wenn es nicht geklappt hat

- **„Der Server hat der App keinen Zugang gewährt.“** Prüfen Sie Benutzernamen und Schlüssel. Klicken Sie noch einmal auf **Schlüssel für den Server erstellen**. Es ist derselbe Schlüssel. Fügen Sie den Befehl in die Serverkonsole ein. Der Name in der App muss derselbe sein, mit dem Sie sich in der Konsole anmelden.
- **Die Konsole fragt nach einem Passwort.** Es steht im Hoster-Bedienfeld oder im Schreiben zum Server. Oft können Sie es dort zurücksetzen. Lässt sich in der Konsole kein Text einfügen? Tippen Sie den Befehl ein.
- **„Der Server ist eingerichtet, antwortet aber von hier aus nicht.“** Die Hoster-Website hat eine eigene Firewall. Öffnen Sie dort die von der App genannten Ports. Amazon Lightsail öffnet bei Ubuntu und Debian zunächst nur 22 und 80.
- **„Dieser Server passt nicht“** oder **„Ein anderes Programm auf dem Server belegt bereits einen vom VPN benötigten Port.“** Installieren Sie im Hoster-Bedienfeld erneut ein einfaches Ubuntu oder Debian. Dabei wird alles auf dem Server gelöscht.
- **Eine benötigte Website lehnt die Verbindung ab.** Versuchen Sie es mit einem anderen Land oder Anbieter. Für KI-Dienste gibt es [eine eigene Prüfung](ai-services.de.md).
- **Sie brauchen den Server nicht mehr.** Löschen Sie ihn auf der Hoster-Website, sonst zahlen Sie weiter.

Weitere Fragen: [Eigenen Server einrichten](own-server.de.md).

## So bleibt es sicher

- **Aktualisieren Sie das System einmal im Monat.** Die App erledigt das nicht. Geben Sie in der Serverkonsole `sudo -i` und dann `apt update && apt upgrade` ein. Starten Sie den Server anschließend im Hoster-Bedienfeld neu.
- **Schützen Sie Ihr Hoster-Konto.** Wer Zugriff darauf bekommt, kontrolliert den Server. Verwenden Sie ein Passwort, das Sie sonst nirgends verwenden, und schalten Sie die Anmeldung in zwei Schritten ein.
- **Geben Sie niemandem die Schlüsseldatei oder das Serverpasswort.** Für Freunde reicht ein Code oder Link aus der App. Sie sind dafür verantwortlich, was Ihr Freund über Ihren Server tut.

## Wenn Sie einen Proxy statt eines VPN brauchen

Ein Proxy ändert die Adresse eines einzelnen Programms oder Browserprofils. Er verschlüsselt nicht alles, was der Computer tut. Der Anbieter sieht, welche Websites Sie darüber öffnen. Kaufen Sie Proxys mit Benutzername und Passwort. Ohne diese Angaben kann jeder die Adresse nutzen, der sie kennt.

| Art | Was ist das? | Wofür geeignet? | Üblicher Preis |
| --- | --- | --- | --- |
| Rechenzentrum | Adresse eines Servers | Schnell und günstig: Preise prüfen, Skripte und Websites ohne strengen Schutz | etwa 0,50–2,50 $ im Monat für eine eigene Adresse; etwa 3 $ für hundert geteilte |
| Privatanschluss (Residential) | Adresse eines privaten Internetanschlusses | Websites, die Rechenzentren ablehnen | etwa 1–8 $ pro Gigabyte |
| Mobilfunk | Adresse eines Mobilfunknetzes | Strengste Websites; für andere meist unnötig | ab 2 $ pro Gigabyte oder etwa 10 $ pro Tag für eine Adresse |

Geteilte Proxys sind günstiger. Eine Website kann sie aber wegen anderer Nutzer gesperrt haben. Bei Proxys über private Anschlüsse wird nach Gigabyte abgerechnet. Videos werden damit teuer. Fragen Sie den Anbieter, woher die privaten Adressen stammen und ob ihre Inhaber zugestimmt haben.

### Proxy-Anbieter

Die Auswahl ist dieselbe: ein Preis auf der eigenen Website ohne Konto, eine kleine Erstbestellung ohne Anruf oder Vertrag und Zahlungsmittel auf der Website. Anbieter, die laut Website nur an Unternehmen verkaufen, stehen nicht hier. **Wir erhalten kein Geld dafür und empfehlen niemanden besonders.**

<!-- sellers: proxies -->

| Anbieter | Rechenzentrum | Privatanschluss | Mobilfunk | Zahlungsmittel | Was wird verlangt? | Günstig testen |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | 0,50 $ pro GB | 1 $ pro GB | 2 $ pro GB | Karten, Google Pay, Apple Pay, Alipay; Kryptowährungen nach Identitätsprüfung | Bei Zahlung mit Kryptowährung ein Dokument | Erste Bestellung 5 $, danach jeweils ab 50 $. Der Anbieter verspricht für die erste Bestellung innerhalb von 7 Tagen eine Erstattung; Kryptowährungen werden nicht zurückerstattet |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | 100 geteilte Adressen für 3,50 $ im Monat | 4 $ pro GB | 8 $ pro GB; an diesem Tag mit Rabatt 4 $ | Karten, PayPal, Google Pay, Apple Pay, Alipay, Kryptowährungen (nicht bei allen Arten) | Auf den gelesenen Seiten nicht gefunden | 3 Tage und 100 MB kostenlos, danach beginnt der Tarif automatisch. Erstattung innerhalb von 14 Tagen, wenn höchstens 20 % genutzt wurden |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 5 eigene für 9 $ für 30 Tage | 7,35 $ pro GB | 10,11 $ pro Tag oder 130 $ für 30 Tage je Adresse | Karten, PayPal, Google Pay, Apple Pay, Alipay, Kryptowährungen | Bei PayPal: Identitätsnachweis | Für private Anschlüsse Erstattung innerhalb von 24 Stunden, falls sie nicht funktionieren und höchstens 100 MB genutzt wurden. Kryptowährungen werden nicht zurückerstattet |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | 1 $ pro Adresse im Monat | 5 $ pro GB | 7,50 $ pro GB | Karten, PayPal, Google Pay, Apple Pay. Keine Kryptowährungen | Alle füllen ein Formular aus: Firmenname, Kontaktangaben und Verwendungszweck. Laut Anbieter wird mindestens ein Viertel abgelehnt | Kleinster Tarif 15 $ im Monat, keine Erstattung. Kostenlose Probe nur auf Anfrage |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | ab 0,49 $ pro Adresse; die Bestellung nennt die Laufzeit | 3,50 $ pro GB | ab 10 $ pro Adresse; die Bestellung nennt die Laufzeit | Karten, PayPal, Kryptowährungen | Auf den gelesenen Seiten nicht gefunden | Erstattung oder ein anderer Proxy innerhalb von 24 Stunden, falls er nicht funktioniert |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | 2,50 $ pro Adresse in den USA im Monat, ab 5 Adressen | 3,50 $ pro GB | ab 250 $ im Monat | Karten, PayPal. Keine Kryptowährungen | Auf den gelesenen Seiten nicht gefunden | Kostenlose Probe ohne Karte. Rechenzentrum: Erstattung innerhalb von 2 Tagen |
| [Webshare](https://www.webshare.io/pricing) | 100 geteilte Adressen für 2,99 $ im Monat | 3,50 $ pro GB | nicht gefunden | Karten; Google Pay und Apple Pay auf dem Handy | Auf den gelesenen Seiten nicht gefunden | 10 geteilte Adressen und 1 GB im Monat kostenlos, ohne Karte. Erstattung innerhalb von 2 Tagen bei wenig Datenverkehr |

<!-- /sellers: proxies -->

Wir haben nichts geraten: „nicht gefunden“ heißt, dass die gelesenen Seiten keinen solchen Preis nennen. Steuern können hinzukommen.

### Vor einer größeren Bestellung prüfen

1. Kaufen Sie die kleinste Menge: eine Adresse, ein Gigabyte oder einen Tag.
2. Klicken Sie am Computer auf **Ich habe einen eigenen Proxy**. Öffnen Sie auf Android **Mehr → Eigener Server oder Proxy**. Fügen Sie die Anbieterzeile ein und klicken Sie auf **Prüfen und verbinden**.
3. Prüfen Sie auf der Seite [Geschwindigkeit und Sauberkeit](../vpn/speed-and-cleanliness.md) das Land, die Geschwindigkeit und die Listen, in denen die Adresse steht.
4. Öffnen Sie die gewünschte Website. Funktioniert es ein oder zwei Tage? Dann können Sie mehr kaufen.

Funktioniert es nicht? Schreiben Sie sofort dem Anbieter. Für eine Erstattung bleiben oft nur ein oder zwei Tage.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
