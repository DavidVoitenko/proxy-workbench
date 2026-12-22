# Proxy Workbench

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · **Français** · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) <!-- 简体中文: README.zh-CN.md -->

[Télécharger](#télécharger-la-version-333) · [Guide d’utilisation](docs/manual.en.md) · [Carte des fonctions · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [VPN](docs/vpn-personal.md) · [Feuille de route](docs/next.md#en)

*Le lien vers le manuel ouvre la version anglaise.*

**Trouvez des proxys gratuits qui fonctionnent avec les services dont vous avez besoin.**

Pas besoin de liste : Proxy Workbench collecte des adresses dans des sources publiques, envoie de vraies requêtes aux services que vous choisissez et garde les proxys qui renvoient la réponse attendue. Vous voyez les temps de réponse et la raison des échecs. Exportez les adresses retenues ou utilisez-les via une seule passerelle locale. Vous pouvez aussi importer vos propres proxys.

**[Essayer la démo](https://davidvoitenko.github.io/proxy-workbench/demo.html)　·　[Télécharger la version 3.3.3](#télécharger-la-version-333)　·　[Configurer le VPN sur Android](docs/personal-vpn-android.md)**

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Tableau des résultats de Proxy Workbench avec le temps de réponse et le résultat de la vérification de chaque proxy" width="900"></a>

*Cliquez sur la capture d’écran pour découvrir l’interface avec des données d’exemple.*

## Télécharger la version 3.3.3

Les versions Windows et Mac incluent déjà Python. Sauvegardez votre espace de travail avant une mise à jour.

> **Les versions 3.3.3 pour Mac et Windows n’ont pas de signature d’éditeur.** Avant d’ouvrir un fichier téléchargé, comparez son SHA-256 avec la valeur fournie par une source fiable pour la même version et le même nom de fichier, sur les 64 caractères. **N’ouvrez pas le fichier** si la somme de contrôle est absente ou différente, ou si un avertissement persiste. Une somme de contrôle identique ne confirme pas l’identité de l’éditeur. [Que faire si votre système affiche un avertissement](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>Comment vérifier le SHA-256</summary>

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

</details>

| Système | Télécharger |
| --- | --- |
| Windows x64 | [Programme d’installation](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [ZIP portable](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip) |
| Mac · Apple Silicon | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip) |
| Mac · Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip) |
| Android 10+ · ARM64 · Workbench VPN | [APK](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk.sha256) |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Installation](docs/manual.en.md#install) |

[Tous les fichiers](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.3.3) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS) · [Code source](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz)

## Démarrage rapide

1. Commencez avec les sources publiques déjà sélectionnées dans **Sources**, ou ajoutez vos propres adresses HTTP, HTTPS, SOCKS4 ou SOCKS5. Conservez les entrées protégées par mot de passe dans **Mes proxys**.
2. Indiquez le site et la réponse attendue, puis lancez une vérification. Ouvrez une ligne dans **Résultats → À jour** pour voir chaque tentative.
3. Exportez les adresses retenues ou démarrez la [passerelle locale](docs/manual.en.md#gateway) et saisissez son adresse dans votre application.

## Ce que vous pouvez faire

- **Découvrir et comparer des sources.** Les nouvelles installations activent 106 sources publiques prises en charge. Ajoutez vos propres listes, voyez quelles sources fournissent des adresses fonctionnelles uniques et combien de temps les résultats restent utilisables.
- **Tester selon votre besoin réel.** Vérifiez un ou plusieurs services que vous avez le droit de tester. Définissez la réussite par le statut ou le contenu attendu, comparez les temps de réponse et le détail des échecs, puis relancez la vérification pour garder des résultats à jour. Une réussite ne vaut que pour ce service et cette vérification.
- **Utiliser les adresses vérifiées.** Filtrez et exportez les résultats, passez par une passerelle HTTP/SOCKS5 locale ou lancez les vérifications sur un NAS avec Docker. L’API locale, MCP et n8n servent aux intégrations. Workbench VPN pour Android est une application distincte pour vos propres serveurs ; elle ne fournit pas de serveurs VPN.

## Agents IA, n8n et scripts

- **Serveur MCP pour agents IA.** 18 outils : état du pool et de la passerelle, avancement des tâches et, avec votre accord explicite, une vérification privée ou une exécution approuvée. En lecture seule par défaut, avec un quota de requêtes par agent. Il ne communique qu’avec un Proxy Workbench lancé sur `127.0.0.1`.
  Configuration du client, outils et limites : [guide MCP](docs/mcp-status.md)
- **Nœuds communautaires n8n.** Installez `n8n-nodes-proxy-workbench` dans votre n8n auto-hébergé (Settings → Community nodes) : surveillance de la passerelle, déclencheur, vérifications et état des exécutions. [Guide n8n](docs/n8n.md)
- **N’importe quelle application, n’importe quel script.** Faites-les passer par la passerelle rotative `127.0.0.1:8899` (HTTP et SOCKS5 sur un seul port), ou utilisez l’[API locale](docs/api.md) et l’[image Docker](docs/docker.md).

## Nouveautés de la version 3.3.3

- **VPN pour Android.** Sélectionnez vos propres serveurs Trojan/TLS dans l’application de bureau et transférez-les sur votre téléphone dans un seul fichier. La liste est chiffrée par défaut. [Configurer Workbench VPN](docs/personal-vpn-android.md)
- **Le port de la passerelle ne change pas.** Changez de réseau sous Windows sans modifier les réglages de proxy de chaque application.
- **Contrôles Windows via Alt+Tab.** Si l’icône de la zone de notification manque sous Windows 11 ARM64, basculez vers la fenêtre Proxy Workbench. Vous pouvez y ouvrir l’interface, démarrer ou suspendre la passerelle, ou quitter l’application.

## Carte des fonctions

Sur 196 demandes, **129 ont été vérifiées** et **24 sont implémentées et attendent une vérification**. Cliquez sur un nombre pour voir les fonctions concernées, les environnements testés et le travail restant. La carte interactive est en russe.

| Domaine | [Vérifié](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified) | [À vérifier](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) | [Commencé](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) | [Non commencé](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open) | [Reporté](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred) | [Hors périmètre](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Fonctions principales](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core) | [54](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=verified) | [7](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=review) | [2](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=partial) | 0 | 0 | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=limited) |
| [Extensions](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra) | [22](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=verified) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=review) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=partial) | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=open) | 0 | [3](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=limited) |
| [VPN et outils associés](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn) | [53](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=verified) | [13](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=review) | [8](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=partial) | 0 | [5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=deferred) | [19](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=limited) |
| **[Les 196 demandes](https://davidvoitenko.github.io/proxy-workbench/roadmap.html)** | **[129](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified)** | **[24](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review)** | **[14](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial)** | **[1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open)** | **[5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred)** | **[23](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited)** |

**VPN et appareils.** Workbench VPN pour Android 10+ ARM64 nécessite vos propres serveurs. Aucun serveur n’est inclus. Sur ordinateur, un tunnel pour tout le système demande des services distincts. [Connexions personnelles](docs/vpn-personal.md) · [Profils d’appareils](docs/vpn-devices.md) · [31 demandes VPN · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Contribuer

Première visite ? Choisissez une [tâche pour débuter](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). Chacune indique les fichiers concernés et comment vérifier le résultat. Questions et idées sont les bienvenues dans les [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), en anglais ou en russe. Les étapes sont décrites dans [CONTRIBUTING.md](CONTRIBUTING.md).

Merci à toutes les personnes qui ont aidé :

[![Contributeurs](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

[Tous les guides](docs/README.md) · [API](docs/api.md) · [Docker](docs/docker.md) · [Confidentialité](docs/privacy.md) · [Journal des modifications](CHANGELOG.md) · [Contribuer](CONTRIBUTING.md) · [MIT](LICENSE)
