# Roadmap

[English](next.md#en) · [Русский](next.md#ru) · [Українська](next.uk.md) · [Deutsch](next.de.md) · [Español](next.es.md) · [Français](next.fr.md) · [Italiano](next.it.md) · [Polski](next.pl.md) · [Português](next.pt.md) · [Türkçe](next.tr.md) · [日本語](next.ja.md) · [简体中文](next.zh-CN.md)

## I prossimi passi

L’obiettivo è **aprire internet con un solo pulsante su tutti i dispositivi di casa**. L’app è già disponibile per computer e telefoni Android. Ecco cosa viene dopo:

| Cosa | Perché | Da dove cominciamo |
| --- | --- | --- |
| **Il telefono raggiunge il computer** | Basta un telefono, senza computer | Trovare proxy gratuiti, aprire i siti che devono funzionare, usare Telegram senza server e supportare i telefoni con processore a 32 bit. |
| **TV** | Aprire video e app che non sono disponibili nel tuo paese | Workbench VPN per Android TV e Google TV, con comandi dal telecomando. Per le altre TV, tramite router o computer. |
| **PlayStation, Xbox, Nintendo Switch** | Sulle console non si può installare una VPN | Un computer o un telefono condivide una rete già protetta. Proveremo anche i giochi: ritardo, chat vocale e tipo di NAT. |
| **Router** | Configurarlo una volta per avere internet in tutta casa | Un pacchetto per OpenWrt con lo stesso pulsante, poi per altri router. |
| **La nostra app per iPhone e Apple TV** | Non dover cercare app di altri | Serve un account sviluppatore Apple a pagamento. |
| **Estensione per il browser** | Per i computer su cui non si può installare un programma | Chrome, Firefox ed Edge, con un pulsante e un elenco di siti. |
| **Modalità giochi** | Ridurre il ritardo e usare la chat vocale | Scelta del server in base al ritardo e alla perdita di dati, supporto UDP e verifica prima di avviare il gioco. |
| **Un elenco verificato ogni ora** | Trovare un proxy funzionante in pochi secondi | Un server del progetto controlla gli elenchi pubblici e invia all’app un risultato firmato. Il traffico di nessuno passa da quel server. |
| **Una mappa di cosa funziona e dove** | Sapere in anticipo quale metodo funziona con il tuo operatore | Segnalazioni facoltative, senza indirizzi né nomi, con un riepilogo per paese. |
| **Server per la famiglia** | Un server per tutti i tuoi cari, senza configurazioni da fare sui loro dispositivi | Un invito con un link, limiti e un nuovo indirizzo se quello vecchio viene bloccato. |
| **Store di app** | Installare con un passaggio | F-Droid, Google Play, Microsoft Store e Homebrew. |
| **Verifica indipendente della sicurezza** | Potersi fidare senza basarsi solo sulle nostre parole | Un controllo esterno della VPN e dell’app Android, con rapporto pubblico. |

Sono piani, non promesse: non ci sono date e l’ordine può cambiare. [Proponi un’idea o scegli un’attività](https://github.com/DavidVoitenko/proxy-workbench/issues).

## Cosa stiamo completando

[Русский](next.md#ru) · [Funzioni disponibili](../readme/README.it.md) · [Scarica](../readme/README.it.md#download)

[Tracker interattivo in russo](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [Da verificare](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) · [In corso](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) · [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

| Ambito | Prossimi passi |
| --- | --- |
| Internet aperto | Provare i metodi per aggirare i blocchi e la procedura guidata per le reti con elenchi di siti consentiti, dove ci sono blocchi reali; raccogliere segnalazioni sugli operatori. |
| Telefoni e modem | Provare l’app Android, il trasferimento delle chiavi su iPhone e il cambio dell’indirizzo del modem su dispositivi reali. |
| Windows, Mac e Linux | Provare il proxy di sistema, il DNS cifrato e il tunnel di sistema su più computer, anche dopo la sospensione e il cambio di rete. |
| Installazione e aggiornamenti | Firmare le app per Windows e Mac e pubblicare i pacchetti su WinGet e PyPI. |
| Proxy privati e cloud | Verificare il cambio di indirizzo e il calcolo dei costi con account reali dei provider. |
| Codice | Riordinare i moduli in cartelle senza cambiarne il comportamento. |

Non abbiamo ancora fissato le date. Alcune funzioni si possono già provare su determinati sistemi. Condizioni e risultati delle verifiche sono indicati nella [tabella dei requisiti](implementation.ru.md). Le attività rimandate e i limiti del prodotto sono segnalati a parte. Per ora non è prevista un’uscita per queste funzioni.
