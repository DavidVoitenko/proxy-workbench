---
layout: guide
lang: de
title: "Darf ich Proxy Workbench bei der Arbeit nutzen?"
description: "Kommerzielle und interne Nutzung ist unter AGPL-3.0 und GPL-3.0 erlaubt. Was die Lizenz in einfachen Worten bedeutet und was Sie Ihre IT fragen sollten."
entrance: open
order: 4.8
---

# Darf ich Proxy Workbench bei der Arbeit nutzen?

[English](use-at-work.md)

Ja. Die Open-Source-Lizenzen von Proxy Workbench erlauben die kostenlose Nutzung in Unternehmen, auch für kommerzielle und interne Zwecke. Fragen Sie Ihre IT-Administration, bevor Sie es auf einem Arbeitscomputer installieren oder im Firmennetz nutzen. Diese Seite ist keine Rechtsberatung.

## AGPL-3.0 und GPL-3.0 in einfachen Worten

- **Computerprogramm, Python-Paket und Container:** [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE).
- **Android-App:** [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) (die Mihomo-Engine ist darin eingebaut).
- **Interne und kommerzielle Nutzung:** kostenlos erlaubt. Kopien innerhalb einer Organisation auszuführen gilt nicht als Weitergabe ([GNU GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#InternalDistribution)).
- **Änderungen, die im Unternehmen bleiben:** Sie müssen sie nicht veröffentlichen, solange niemand außerhalb Ihrer Organisation die geänderte Kopie erhält oder über ein Netzwerk darauf zugreift.
- **Änderungen, die weitergegeben oder über ein Netzwerk angeboten werden:** Wenn Sie eine geänderte Kopie an andere weitergeben oder unter AGPL-3.0 externe Nutzer eine geänderte Version über ein Netzwerk nutzen lassen, müssen Sie ihnen den geänderten Quellcode unter derselben Lizenz bereitstellen ([AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html)).
- **Es gibt keine Garantie.** Mehr: [Lizenzen](../program/licences.md).

## Arbeitscomputer und Firmendaten

1. **Fragen Sie zuerst Ihre IT-Administration.** Firmenrichtlinien schränken oft das Installieren von Apps, das Ändern von Proxy- oder DNS-Einstellungen oder das Umgehen der Firmen-Firewall ein.
2. **Senden Sie niemals Arbeitsdaten über Server von Fremden.** Kostenlose öffentliche Server und Proxys gehören unbekannten Personen, die Website-Namen und unverschlüsselten Datenverkehr sehen ([Wie sicher ist das?](is-it-safe.de.md)). Nutzen Sie für Arbeitsaufgaben nur genehmigte Firmen-Proxys oder [Ihren eigenen Server](own-server.de.md).
3. **Für die Sicherheitsprüfung.** Jeder Zielhost und jede lokale Datei ist in der [Technischen Datenschutzreferenz](../privacy-technical.md) dokumentiert. Automatische Update-Prüfungen lassen sich mit `PROXY_WORKBENCH_UPDATES=off` ausschalten.
4. **Lizenzen in der App lesen.** Öffnen Sie am Computer **So funktioniert es → Lizenzen**. Öffnen Sie auf Android **Mehr → Hilfe → Lizenzen**.

Prüfen Sie auch die lokalen Regeln: [Ist ein VPN dort legal, wo Sie leben?](is-vpn-legal.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
