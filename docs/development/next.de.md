# Roadmap

[English](next.md#en) · [Русский](next.md#ru) · [Українська](next.uk.md) · [Deutsch](next.de.md) · [Español](next.es.md) · [Français](next.fr.md) · [Italiano](next.it.md) · [Polski](next.pl.md) · [Português](next.pt.md) · [Türkçe](next.tr.md) · [日本語](next.ja.md) · [简体中文](next.zh-CN.md)

## Was als Nächstes kommt

Das Ziel: **Mit einem Knopf auf jedem Gerät zu Hause ins Internet gehen.** Computer und Android-Handys gibt es schon. Als Nächstes:

| Was | Wozu | Erster Schritt |
| --- | --- | --- |
| **Das Telefon holt zum Computer auf** | Ein Telefon reicht, Sie brauchen keinen Computer | Kostenlose Proxys finden, Webseiten festlegen, die sich öffnen müssen, Telegram ohne Server und Telefone mit 32-Bit-Prozessor. |
| **Fernseher** | Videos und Apps öffnen, die in Ihrem Land fehlen | Workbench VPN für Android TV und Google TV, mit Bedienung über die Fernbedienung. Andere Fernseher lassen sich über einen Router oder Computer verbinden. |
| **PlayStation, Xbox, Nintendo Switch** | Auf einer Spielkonsole lässt sich kein VPN installieren | Ein Computer oder Handy teilt eine bereits geschützte Netzwerkverbindung. Für Spiele prüfen wir zusätzlich Verzögerung, Sprachchat und NAT-Typ. |
| **Router** | Einmal einrichten, dann funktioniert es im ganzen Zuhause | Ein Paket für OpenWrt mit demselben Knopf, danach für weitere Router. |
| **Eigene App für iPhone und Apple TV** | Sie müssen nicht nach anderen Apps suchen | Dafür ist ein kostenpflichtiges Apple-Entwicklerkonto nötig. |
| **Browser-Erweiterung** | Für Computer, auf denen sich kein Programm installieren lässt | Chrome, Firefox und Edge, mit einem Knopf und einer Liste von Webseiten. |
| **Spielmodus** | Weniger Verzögerung, Sprachchat, der funktioniert | Server nach Verzögerung und Paketverlust auswählen, UDP unterstützen und vor dem Spiel prüfen. |
| **Stündlich geprüfte Liste** | In Sekunden den ersten funktionierenden Proxy finden | Ein Server des Projekts prüft öffentliche Listen und gibt der App ein signiertes Ergebnis. Der Datenverkehr anderer läuft nicht über diesen Server. |
| **Karte: Was wo funktioniert** | Vorher wissen, welcher Weg bei Ihrem Anbieter funktioniert | Freiwillige Berichte ohne Adressen und Namen, zusammengefasst nach Ländern. |
| **Server für die Familie** | Ein Server für Ihre Angehörigen, ohne dass sie etwas einrichten müssen | Einladung per Link, Nutzungsgrenzen und eine neue Adresse, falls die alte gesperrt wird. |
| **App-Stores** | Mit einem Schritt installieren | F-Droid, Google Play, Microsoft Store, Homebrew. |
| **Unabhängige Sicherheitsprüfung** | Vertrauen können, ohne sich auf unser Wort verlassen zu müssen | Externe Prüfung des VPN und der Android-App mit öffentlichem Bericht. |

Das sind Pläne, keine Versprechen: Es gibt noch keine Termine, und die Reihenfolge kann sich ändern. [Eigenen Vorschlag machen oder eine Aufgabe übernehmen](https://github.com/DavidVoitenko/proxy-workbench/issues).

## Was wir gerade fertigstellen

[Interaktive Übersicht auf Russisch](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [Muss noch geprüft werden](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) · [In Arbeit](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) · [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

| Bereich | Nächste Schritte |
| --- | --- |
| Offenes Internet | Umgehungsmöglichkeiten und den Assistenten für Netze mit erlaubten Webseiten dort prüfen, wo tatsächlich Sperren bestehen, und Berichte zu Internetanbietern sammeln. |
| Handys und Modems | Die Android-App, die Übertragung von Schlüsseln auf ein iPhone und Adressänderungen bei Modems an echten Geräten prüfen. |
| Windows, Mac und Linux | System-Proxy, verschlüsseltes DNS und Systemtunnel auf verschiedenen Computern prüfen, auch nach dem Ruhezustand und bei einem Netzwechsel. |
| Installation und Aktualisierungen | Windows- und Mac-Apps signieren und Pakete in WinGet und PyPI veröffentlichen. |
| Private Proxys und Cloud-Dienste | Adressänderungen und Kostenschätzungen mit echten Konten bei Anbietern prüfen. |
| Code | Module in Ordner sortieren, ohne ihr Verhalten zu ändern. |

Einige Funktionen lassen sich auf ausgewählten Systemen bereits ausprobieren. Termine für Veröffentlichungen gibt es noch nicht. In der [ausführlichen Übersicht auf Russisch](implementation.ru.md) stehen außerdem zurückgestellte Vorschläge und Einschränkungen des Produkts. Für diese ist noch keine Veröffentlichung geplant.
