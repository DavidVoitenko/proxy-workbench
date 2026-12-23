<!-- Generated. Edit packaging/readme/it.yml and run python packaging/readme/build.py -->

<img src="docs/assets/icon.png" alt="" width="96" height="96">

# Proxy Workbench

**Un’unica app gratuita per due compiti: aprire i siti bloccati dove vivi e trovare proxy che funzionano davvero.** Funziona sul tuo computer: trova un server o un proxy che risponde e ci fa passare il browser e gli altri programmi. Open source, senza registrazione.

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · **Italiano** · [Türkçe](README.tr.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md)

<table>
<tr>

<td width="50%" valign="top">

### Aprire siti bloccati

Sulla tua rete non si aprono i siti di notizie, le app di messaggistica o altri servizi.

**1.** In **Internet aperto** incolla una chiave e premi **Aggiungi una chiave**. La chiave è una riga come `vless://…`, che ricevi da un servizio VPN, da un amico o dal tuo server.

**2.** Premi **Connetti** (la prima volta **Scarica e connetti**) e aspetta la scritta **Connesso**.

**3.** Non hai una chiave? Premi **Non ho una chiave** e scegli un altro modo.

**[Scarica →](#download)**

</td>

<td width="50%" valign="top">

### Trovare proxy funzionanti

Un proxy inoltra le tue richieste a un sito da un altro indirizzo. Serve per test, script e server di casa.

**1.** Apri **Scansione → Avvio rapido** e scegli uno scopo, oppure inserisci un sito su cui hai il permesso di fare prove.

**2.** Premi **Trova e verifica**. L’app prova gli indirizzi presi da elenchi pubblici, per tre minuti al massimo.

**3.** Premi **Copia**, oppure dai al tuo programma un solo indirizzo, quello che trovi in **Gateway rotante**.

**[Prova la demo →](https://davidvoitenko.github.io/proxy-workbench/demo.html)**

</td>

</tr>
</table>

**[Scarica la 4.0.0](#download)** · [Guida utente](docs/manual.en.md) · [Tutte le guide](docs/README.md) · [Sito web](https://davidvoitenko.github.io/proxy-workbench/)

## Cosa sa fare

### Aprire siti bloccati

- **[Chiavi e abbonamenti](docs/start/i-have-a-key.md).** VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, WireGuard. L’app prende la chiave più veloce e la cambia quando smette di funzionare.
- **I siti li scegli tu.** Decidi cosa passa dalla chiave: tutto, solo i siti del tuo elenco, oppure tutto tranne quelli, per esempio la banca.
- **[Senza chiave](docs/start/no-key.md).** Apri alcuni siti direttamente, fai tornare i messaggi di [Telegram](docs/start/telegram.md), oppure usa Cloudflare WARP, i server pubblici o Tor (con Tor Browser installato).
- **[Perché un sito non si apre](docs/start/site-does-not-open.md).** La causa probabile e cosa può aiutare, anche dove [si aprono solo i siti consentiti](docs/start/allowed-sites-only.md).
- **[Il tuo server](docs/start/own-server.md).** Noleggiane uno con Debian o Ubuntu. L’app ti mostra ogni modifica, poi lo configura.
- **Telefono e famiglia.** [Android](docs/start/phone-android.md), [iPhone](docs/start/phone-iphone.md), [l’app su una chiavetta USB](docs/start/without-internet.md) e [il tuo internet per un familiare](docs/start/help-relatives.md), se il tuo provider permette ad altri di collegarsi a te.
- **[Non funziona?](docs/start/it-does-not-work.md)** Cerca il messaggio che vedi e scopri cosa premere.

### Trovare proxy funzionanti

- **[Raccogliere](docs/start/find-free-proxies.md).** Fin dall’inizio sono attivi 112 elenchi pubblici. Aggiungi [un tuo elenco](docs/start/check-my-list.md) e i proxy a pagamento.
- **Verificare.** Tempo di risposta, paese e motivo di ogni errore, con richieste vere ai siti su cui hai il permesso di fare prove. Anche a orari programmati, su un computer o un NAS.
- **[Usare](docs/start/one-address.md).** Un solo indirizzo, `127.0.0.1:8899`, accetta HTTP e SOCKS5 e cambia i proxy al posto tuo. Puoi esportare in TXT, CSV o JSON.
- **[Automatizzare](docs/start/api-mcp-n8n.md).** Script, agenti IA e n8n.

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="La tabella dei risultati di Proxy Workbench con il tempo di risposta e l’esito della verifica di ogni proxy" width="900"></a>

*I risultati di una verifica dei proxy. Clicca sull’immagine per esplorare l’interfaccia con dati di esempio.*

<a id="download"></a>

## Scarica la 4.0.0

Su Windows e Mac non devi installare altro. Alla prima connessione ai siti bloccati l’app scarica da GitHub un componente, circa 20 MB. Stai aggiornando? Prima [salva una copia dei tuoi dati](docs/storage.md#copy-a-workspace-in-desktop).

> **I file della 4.0.0 per Mac e Windows non hanno la firma digitale dell’editore.** Windows e macOS ti avviseranno. Prima controlla che nessuno abbia sostituito il file: il suo SHA-256, un’impronta di 64 caratteri, deve essere uguale a quello scritto nella sua riga di [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **Non aprire il file** se la somma di controllo manca o è diversa. Una somma di controllo che coincide non conferma chi è l’editore. [Cosa fare se il sistema ti avvisa](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>Come controllare lo SHA-256</summary>

Al posto di `FILE` metti il nome del file.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

</details>

Prendi il primo file della tua riga. Il chip o il processore è scritto in **Informazioni su questo Mac**, nel menu Apple.

| Sistema | Download |
| --- | --- |
| Windows (x64, quasi tutti i PC) | [Programma di installazione](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [ZIP portatile](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| Mac con chip Apple (M1 e successivi) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| Mac con processore Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| Android 10+ (ARM64, la maggior parte dei telefoni) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) · [ARMv7](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-armv7.apk) · [x86-64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-x86_64.apk) |
| Linux | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Linux, Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Come si installa](docs/manual.en.md#install) |

[Tutti i download](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Codice sorgente](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

## Cosa non promette

- Nessun metodo funziona su tutte le reti. Dove si aprono solo i siti consentiti, il risultato dipende dall’indirizzo del server, dalla regione e dall’operatore.
- Il progetto non gestisce server e non vende chiavi. I server pubblici e i proxy gratuiti sono di sconosciuti: quando li usi, non inserire mai password e non aprire la banca.
- Questo non è anonimato. Il proprietario di un server vede quali siti visiti, e l’azienda di hosting di solito sa chi noleggia il server.
- Una verifica superata vale per quel sito, in quel momento.
- Le leggi sulle VPN e sui siti bloccati sono diverse da un paese all’altro e cambiano nel tempo. Prima informati su quali valgono per te.
- Non tutto è stato provato su reti vere, e l’app per Android non è mai stata provata su telefoni veri. I risultati finora, in russo: [proxy](https://davidvoitenko.github.io/proxy-workbench/roadmap.html), [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel).

## Privacy

Nessuna registrazione, nessuna statistica d’uso, nessuna segnalazione automatica degli errori. Le chiavi e i risultati restano sul tuo computer.<br>
I siti, i server e i proxy a cui ti colleghi vedono le tue richieste. [Dettagli](docs/privacy.md)

## Per gli sviluppatori

- **[API](docs/api.md).** Avvia le verifiche e leggi i risultati via HTTP locale.
- **[MCP](docs/mcp-status.md).** Un server locale per agenti IA, in sola lettura per impostazione predefinita.
- **[n8n](docs/n8n.md).** Nodi della community `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** La verifica, l’API e il gateway per un server o un NAS.
- **[Riga di comando](docs/guide.md).** `proxy-workbench --help` dal pacchetto Python, `proxy-workbench-cli --help` su Windows, se durante l’installazione la aggiungi al PATH.

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## Come contribuire

È la tua prima volta qui? Scegli una [good first issue](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). In ognuna trovi i file interessati e come controllare il risultato. Domande e idee sono benvenute in [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), in inglese o in russo. I passaggi sono in [CONTRIBUTING.md](CONTRIBUTING.it.md).

Grazie a tutte le persone che hanno dato una mano:

[![Chi ha contribuito](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## Licenza

[MIT](LICENSE). L’app per Android ha una licenza a parte, [GPL-3.0](native/android-vpn/LICENSE).

[Cronologia delle versioni](CHANGELOG.md) · [Prossimi passi](docs/next.it.md)
