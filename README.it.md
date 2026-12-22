# Proxy Workbench

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · **Italiano** · [Türkçe](README.tr.md) · [日本語](README.ja.md) <!-- 简体中文: README.zh-CN.md -->

[Scarica](#scarica-la-versione-333) · [Guida all’uso](docs/manual.en.md) · [Mappa delle funzioni · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [VPN](docs/vpn-personal.md) · [Piani](docs/next.md#en)

*Il collegamento al manuale apre la guida in inglese.*

**Trova proxy gratuiti che funzionano con i servizi che ti servono.**

Non serve una lista: Proxy Workbench raccoglie indirizzi da sorgenti pubbliche, invia richieste reali ai servizi che scegli e conserva i proxy che restituiscono la risposta attesa. Vedi i tempi di risposta e il motivo di ogni errore. Esporta gli indirizzi validi o usali tramite un unico gateway locale. Puoi anche importare i tuoi proxy.

**[Prova la demo](https://davidvoitenko.github.io/proxy-workbench/demo.html)　·　[Scarica la versione 3.3.3](#scarica-la-versione-333)　·　[Configura la VPN su Android](docs/personal-vpn-android.md)**

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Tabella dei risultati di Proxy Workbench con il tempo di risposta e l’esito della verifica di ogni proxy" width="900"></a>

*Fai clic sullo screenshot per provare l’interfaccia con dati di esempio.*

## Scarica la versione 3.3.3

I download per Windows e Mac includono già Python. Fai un backup del tuo spazio di lavoro prima di aggiornare.

> **Le versioni 3.3.3 per Mac e Windows non hanno la firma dell’editore.** Prima di aprire un file scaricato, confronta il suo SHA-256 con il valore di una fonte attendibile per la stessa versione e lo stesso nome di file, controllando tutti e 64 i caratteri. **Non aprire il file** se il checksum manca o è diverso, o se l’avviso non scompare. Un checksum corrispondente non conferma l’identità dell’editore. [Cosa fare se il sistema mostra un avviso](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>Come controllare lo SHA-256</summary>

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

</details>

| Sistema | Scarica |
| --- | --- |
| Windows x64 | [Programma di installazione](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [ZIP portatile](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip) |
| Mac · Apple Silicon | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip) |
| Mac · Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip) |
| Android 10+ · ARM64 · Workbench VPN | [APK](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk.sha256) |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Installazione](docs/manual.en.md#install) |

[Tutti i file](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.3.3) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS) · [Codice sorgente](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz)

## Avvio rapido

1. Inizia dalle sorgenti pubbliche già selezionate in **Sorgenti** oppure aggiungi i tuoi indirizzi HTTP, HTTPS, SOCKS4 o SOCKS5. Conserva le voci protette da password in **I miei proxy**.
2. Indica il sito e la risposta attesa, poi avvia una verifica. Apri una riga in **Risultati → Fresco** per vedere ogni tentativo.
3. Esporta gli indirizzi validi o avvia il [gateway locale](docs/manual.en.md#gateway) e inserisci il suo indirizzo nella tua app.

## Che cosa puoi fare

- **Scoprire e confrontare le sorgenti.** Le nuove installazioni attivano 106 sorgenti pubbliche supportate. Aggiungi le tue liste, scopri quali sorgenti forniscono indirizzi unici funzionanti e controlla per quanto tempo i risultati restano utilizzabili.
- **Verificare i proxy per il tuo caso d’uso.** Controlla uno o più servizi che hai il permesso di testare. Definisci il successo in base allo stato o al contenuto atteso, confronta i tempi di risposta e i dettagli degli errori e ripeti la verifica per mantenere aggiornati i risultati. Un esito positivo vale solo per quel servizio e quella verifica.
- **Usare gli indirizzi verificati.** Filtra ed esporta i risultati, usa un gateway HTTP/SOCKS5 locale o esegui le verifiche su un NAS con Docker. L’API locale, MCP e n8n servono per le integrazioni. Workbench VPN per Android è un’app separata per i tuoi server; non fornisce server VPN.

## Agenti IA, n8n e script

- **Server MCP per agenti IA.** 18 strumenti: stato del pool e del gateway, avanzamento delle attività e, con il tuo consenso esplicito, una verifica privata o una sola esecuzione approvata. In sola lettura per impostazione predefinita, con un limite di richieste per agente. Comunica solo con un Proxy Workbench in esecuzione su `127.0.0.1`.
  Configurazione del client, strumenti e limiti: [guida MCP](docs/mcp-status.md)
- **Nodi della community per n8n.** Installa `n8n-nodes-proxy-workbench` nel tuo n8n self-hosted (Settings → Community nodes): monitor del gateway, trigger, verifiche e stato delle esecuzioni. [Guida n8n](docs/n8n.md)
- **Qualsiasi app o script.** Imposta il gateway rotante `127.0.0.1:8899` (HTTP e SOCKS5 su una sola porta) oppure usa l’[API locale](docs/api.md) e l’[immagine Docker](docs/docker.md).

## Novità della versione 3.3.3

- **VPN per Android.** Seleziona i tuoi server Trojan/TLS nell’app desktop e trasferiscili sul telefono in un solo file. L’elenco è cifrato per impostazione predefinita. [Configura Workbench VPN](docs/personal-vpn-android.md)
- **La porta del gateway non cambia.** Cambia rete su Windows senza modificare le impostazioni proxy di ogni app.
- **Controlli su Windows con Alt+Tab.** Se su Windows 11 ARM64 manca l’icona nell’area di notifica, passa alla finestra di Proxy Workbench. Da lì puoi aprire l’interfaccia, avviare o mettere in pausa il gateway, oppure uscire.

## Mappa delle funzioni

Su 196 richieste, **129 sono state verificate** e **24 sono implementate e in attesa di verifica**. Fai clic su un numero per vedere le singole funzioni, gli ambienti testati e il lavoro rimanente. La mappa interattiva è in russo.

| Area | [Verificato](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified) | [Da verificare](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) | [Iniziato](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) | [Non iniziato](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open) | [Rinviato](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred) | [Fuori ambito](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Funzioni principali](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core) | [54](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=verified) | [7](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=review) | [2](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=partial) | 0 | 0 | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=limited) |
| [Estensioni](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra) | [22](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=verified) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=review) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=partial) | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=open) | 0 | [3](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=limited) |
| [VPN e strumenti correlati](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn) | [53](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=verified) | [13](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=review) | [8](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=partial) | 0 | [5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=deferred) | [19](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=limited) |
| **[Tutte le 196 richieste](https://davidvoitenko.github.io/proxy-workbench/roadmap.html)** | **[129](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified)** | **[24](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review)** | **[14](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial)** | **[1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open)** | **[5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred)** | **[23](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited)** |

**VPN e dispositivi.** Workbench VPN per Android 10+ ARM64 richiede server tuoi. Nessun server è incluso. Su computer, un tunnel per tutto il sistema richiede servizi separati. [Connessioni personali](docs/vpn-personal.md) · [Profili dei dispositivi](docs/vpn-devices.md) · [31 richieste sulla VPN · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Come contribuire

È la tua prima volta qui? Scegli un’[attività per iniziare](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). Ognuna elenca i file coinvolti e come controllare il risultato. Domande e idee sono benvenute nelle [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), in inglese o in russo. I passaggi sono descritti in [CONTRIBUTING.md](CONTRIBUTING.md).

Grazie a chi ha dato una mano:

[![Collaboratori](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

[Tutte le guide](docs/README.md) · [API](docs/api.md) · [Docker](docs/docker.md) · [Privacy](docs/privacy.md) · [Registro delle modifiche](CHANGELOG.md) · [Come contribuire](CONTRIBUTING.md) · [MIT](LICENSE)
