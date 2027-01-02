# Contribuire a Proxy Workbench

[English](../../CONTRIBUTING.md) · [Русский](CONTRIBUTING.ru.md) · [Українська](CONTRIBUTING.uk.md) · [Deutsch](CONTRIBUTING.de.md) · [Español](CONTRIBUTING.es.md) · [Français](CONTRIBUTING.fr.md) · **Italiano** · [Polski](CONTRIBUTING.pl.md) · [Português](CONTRIBUTING.pt.md) · [Türkçe](CONTRIBUTING.tr.md) · [日本語](CONTRIBUTING.ja.md) · [简体中文](CONTRIBUTING.zh-CN.md)

Grazie per il tuo aiuto. Segnalazioni di bug, nuove fonti pubbliche di proxy, traduzioni, documentazione e codice sono tutti benvenuti.

Ti serve solo aiuto per la configurazione? Il [bot di Telegram](https://t.me/ProxyWorkbenchBot) ti guida passo dopo passo. Novità e nuove versioni sono nel [canale Telegram](https://t.me/ProxyWorkbench).

## Modi rapidi per aiutare

**In cinque minuti, senza scrivere codice.** Quello che pubblichi su GitHub è pubblico e mostra il tuo nome utente GitHub. Se questo può crearti problemi, non pubblicare nulla.

- **[Dicci se funziona sulla tua rete](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml).** Quattro scelte. Le risposte compongono la tabella [Dove funziona](../readme/README.it.md#where-it-works).
- **[Vota un’idea](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop)** con la freccia accanto, oppure proponi la tua.
- **[Invia un elenco](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml)** di proxy o server gratuiti che si aggiorna da solo.
- **[Segnala una frase che suona male](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml)** nella tua lingua.

**Se hai più tempo**

- **Segnala un bug:** usa il [modulo](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=bug_report.yml) indicando il sistema operativo, la versione e cosa ti aspettavi. Le informazioni diagnostiche in **Come funziona** sono molto utili.
- **Migliora una traduzione.** Segui la [guida alla traduzione di una pagina](../development/translating.md). Esegui `python packaging/locale_coverage.py --summary` per vedere quali dei 12 dizionari dell’interfaccia hanno bisogno di aiuto.
- **Scegli un’attività** con l’etichetta [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) o [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted), oppure una voce nella [roadmap](https://github.com/DavidVoitenko/proxy-workbench/issues/17).

Chiunque veda accettata una propria modifica viene citato nelle note della versione successiva e mostrato nella pagina principale. Se non lo desideri, indicalo nella pull request. Leggi anche [come ci trattiamo a vicenda](../../.github/CODE_OF_CONDUCT.md).

## La tua prima pull request

1. Scegli una issue con l’etichetta [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) e lascia un commento, così nessun altro inizierà lo stesso lavoro. Ogni issue indica i file interessati e come verificare il risultato.
2. Crea un fork del repository e segui la guida [Configurare l’ambiente di sviluppo](#configurare-lambiente-di-sviluppo).
3. Fai la modifica ed esegui i test indicati nella issue, per esempio `python -m unittest tests.project.test_feature_map`. Prima di aprire la pull request, se puoi, esegui tutta la suite con `python packaging/run_tests.py`.
4. Apri una pull request spiegando cosa vede l’utente prima e dopo la modifica e indicando il numero della issue (`Fixes #123`).

Puoi fare domande nella issue o nelle [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions). Va bene scrivere in russo o in inglese.

## Mantenere aggiornato il link alle sponsorizzazioni

[GitHub Sponsors](../../.github/FUNDING.yml) è l’unica piattaforma di finanziamento configurata in questa copia. Il nome utente corrisponde al proprietario del repository originale. Prima di pubblicare, verifica che il proprietario abbia un profilo Sponsors pubblico e attivo e che le sponsorizzazioni siano abilitate per il repository. Un link che porta al normale profilo utente non dimostra che sia possibile fare donazioni. Segui le [istruzioni di GitHub per il pulsante Sponsors](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/displaying-a-sponsor-button-in-your-repository).
Se mantieni un fork, controlla chi riceverà le sponsorizzazioni prima di attivarle. Workbench non gestisce pagamenti, non mostra offerte di affiliazione e non modifica i controlli disponibili per chi contribuisce.

## Per chi gestisce il progetto: la pagina su GitHub

I file si trovano in `packaging/community`. `python packaging/community/setup_github.py` confronta le etichette, i messaggi di apertura delle Discussions e le prime attività con la pagina senza modificare nulla. Indica una sola parte e aggiungi `--apply` per salvarla. Ogni lunedì il workflow **Where it works** conta le segnalazioni sulla rete e aggiorna la tabella e le immagini nel README. Le segnalazioni con l’etichetta `invalid` vengono escluse. Il testo di ogni versione cita automaticamente le persone dietro i suoi commit.

## Tenere aggiornata la guida

Una modifica visibile a chi usa l’app deve includere la relativa documentazione nella stessa pull request. Se cambia un’azione dell’utente, aggiorna insieme [il manuale in inglese](../program/manual.en.md) e [quello in russo](../program/manual.ru.md). Mantieni gli stessi identificatori di sezione nelle due lingue, così il cambio di lingua lascia il lettore nello stesso punto. Per una nuova funzione, aggiungi un link alla guida specifica nell’[indice della documentazione](../README.md). Segnala le funzioni che richiedono una copia di sviluppo del repository. In entrambi i README, le istruzioni di installazione devono corrispondere alle versioni effettivamente pubblicate.

## Mantenere i moduli ben delimitati

Dalla copia locale esegui `python -I -B -S packaging/module_sizes.py` per elencare i dieci file sorgente scritti a mano più lunghi. Per controllare la soglia proposta di 2.000 righe, esegui lo stesso comando con `--limit 2000`. Il conteggio riguarda le righe fisiche dei file tracciati, esclusi i test, i cataloghi, i dati e i sei [file assemblati per il browser](../../frontend/README.md). Aggiungi i nuovi file all’indice di Git prima di contarli. La soglia facoltativa segnala tutti i file che la superano e restituisce il codice di uscita 1 se ce ne sono. Non blocca né la pubblicazione di una versione né un merge.

Dividi i moduli grandi in base alle responsabilità. Mantieni funzionanti gli import pubblici ed esegui gli stessi test di comportamento prima e dopo lo spostamento. Invia le modifiche al comportamento separatamente, così chi revisiona può confrontare le due versioni.

## Mettere ogni file nella sua cartella

[Dove si trova cosa](../architecture.md) indica cosa va in ogni cartella. Se il tuo branch o la tua pull request è precedente a questa struttura di cartelle, non va perso nulla: fai il merge di `main` nel branch ed esegui `python packaging/layout/move.py`. Lo script sposta i tuoi nuovi file nelle cartelle giuste e corregge import, percorsi e link. Se il merge ti risulta difficile, lascia la pull request così com’è e la trasferiamo noi con `packaging/layout/patch.py`.

## Configurare l’ambiente di sviluppo

Usa Python 3.11 o una versione più recente e Git. La [guida API](../automation/api.md) descrive l’invio delle attività, l’avanzamento, i risultati e i nuovi tentativi.

```sh
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m proxy_workbench --version
```

Su Windows, attiva l’ambiente in PowerShell con `.venv\Scripts\Activate.ps1`. Esegui `python -m proxy_workbench` per aprire l’interfaccia desktop.

## Codice del browser

Modifica i sorgenti di `index.html`, `style.css`, `app.js`, `personal.js`, `providers.js` e `vpn-preview.js` in [frontend](../../frontend/README.md). Esegui `python -I -B -S frontend/build.py --write` e fai commit dei sorgenti aggiornati insieme ai file generati. I file distribuiti ai browser sono usati anche dai test del browser, che restano invariati. Modifica gli altri script e i dieci pacchetti di lingua aggiuntivi direttamente in `proxy_workbench/ui`.

## Verifiche

Dalla radice del repository esegui gli stessi test locali usati da CI. I test usano dati sintetici, file di test locali e database temporanei.

```sh
python packaging/run_tests.py
node --check proxy_workbench/ui/app.js
```

Durante la ricerca e l’esecuzione dei test, il runner limita all’indirizzo locale (loopback) le chiamate Python a socket e DNS. Un tentativo esterno fa fallire l’esecuzione anche se l’applicazione intercetta l’eccezione. I processi Python figli che ereditano l’ambiente del runner e caricano `sitecustomize` usano lo stesso controllo. Gli altri eseguibili, compreso Node, hanno bisogno dei propri file di test locali. Per verificare offline l’intero albero dei processi, usa l’isolamento di rete del sistema operativo.

I normali test del gateway usano un’interfaccia simulata e verificano l’indirizzo di bind richiesto mentre il listener serve loopback. Per provare una vera interfaccia LAN privata su una rete fidata, esegui separatamente `python -m unittest tests.support.live_lan.LiveLanRecipeTests`. Il test apre brevemente un listener autenticato sull’interfaccia scelta e segnala che viene saltato se non è disponibile un’interfaccia privata.

Per le modifiche all’API di controllo, aggiorna insieme le route corrispondenti e il [documento OpenAPI incluso nel pacchetto](../../proxy_workbench/openapi.json). Verifica l’API con `python -m unittest tests.web.api.test_apiv1_service tests.proxies.checks.test_api_combined_run`. Il test di tenuta facoltativo dell’API si esegue su macOS e Linux con `python -m tests.support.soak_api --seconds 900`.

## Licenza del tuo contributo

I nuovi contributi sono soggetti alla licenza della cartella che modifichi: GPL-3.0-only in `native/android-vpn`, MIT in `integrations/n8n`, `integrations/home-assistant`, `examples/` e nelle ricette di integrazione in `integrations/`, AGPL-3.0-only in tutte le altre cartelle.

Inviando un contributo, permetti all’autore del progetto (Davyd Voitenko) di pubblicarlo anche con altri termini. Mantieni i diritti d’autore e il diritto di usare il tuo codice ovunque. Non devi firmare nulla.

- Invia solo ciò che hai scritto tu o che puoi ridistribuire. Per codice di altre persone, indica l’autore, l’indirizzo e la licenza.
- Non copiare codice da `native/android-vpn` in altre cartelle: la licenza GPL si estenderebbe anche a quelle. La direzione opposta va bene.
- Una nuova libreria può fermare la compilazione con il messaggio «no known license». [Cosa fare in quel caso](../program/licences.md#for-contributors).

## Pull request

- Limita ogni pull request a una sola modifica e aggiungi o aggiorna i test.
- Descrivi cosa vedrà l’utente prima e dopo la modifica.
- Aggiungi una riga sotto **Unreleased** in [CHANGELOG.md](../../CHANGELOG.md).
- I test automatici (CI) devono passare su Linux, macOS e Windows.

## Sicurezza

Segnala le vulnerabilità in privato tramite gli [avvisi di sicurezza GitHub](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), non in una issue pubblica.

## Uso responsabile

I contributi devono rispettare lo scopo del progetto: esperimenti tecnici, misurazioni della disponibilità e controlli di qualità. Vedi [Privacy and responsible use](../privacy.md#before-your-first-check) (in inglese).
