<!-- Generated. Edit packaging/readme/fr.yml and run python packaging/readme/build.py -->

<img src="docs/assets/icon.png" alt="" width="96" height="96">

# Proxy Workbench

**Une seule application gratuite pour deux choses : ouvrir les sites bloqués là où vous vivez et trouver des proxys qui fonctionnent vraiment.** Elle tourne sur votre ordinateur, trouve un serveur ou un proxy qui répond et y fait passer votre navigateur et vos autres programmes. Open source, sans compte.

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · **Français** · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md)

<table>
<tr>

<td width="50%" valign="top">

### Ouvrir des sites bloqués

Les sites d’actualité, les messageries ou d’autres services ne s’ouvrent pas sur votre réseau.

**1.** Dans **Internet ouvert**, collez une clé et cliquez sur **Ajouter une clé**. Une clé est une ligne comme `vless://…`, fournie par un service VPN, un ami ou votre propre serveur.

**2.** Cliquez sur **Se connecter** (la première fois, **Télécharger et se connecter**) et attendez de voir **Connecté**.

**3.** Pas de clé ? Cliquez sur **Je n’ai pas de clé** et choisissez une autre solution.

**[Télécharger →](#download)**

</td>

<td width="50%" valign="top">

### Trouver des proxys qui fonctionnent

Un proxy transmet vos demandes à un site depuis une autre adresse. Pour les tests, les scripts et les serveurs à la maison.

**1.** Ouvrez **Recherche → Démarrage rapide** et choisissez un objectif, ou saisissez un site que vous avez le droit de tester.

**2.** Cliquez sur **Trouver et vérifier**. L’application teste des adresses de listes publiques pendant trois minutes au maximum.

**3.** Cliquez sur **Copier**, ou donnez à votre programme une seule adresse, indiquée dans **Passerelle rotative**.

**[Essayer la démo →](https://davidvoitenko.github.io/proxy-workbench/demo.html)**

</td>

</tr>
</table>

**[Télécharger la version 4.0.0](#download)** · [Guide d’utilisation](docs/manual.en.md) · [Tous les guides](docs/README.md) · [Site web](https://davidvoitenko.github.io/proxy-workbench/)

## Ce que fait l’application

### Ouvrir des sites bloqués

- **[Clés et abonnements](docs/start/i-have-a-key.md).** VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, WireGuard. L’application prend la clé la plus rapide et en change quand elle ne répond plus.
- **Les sites de votre choix.** Vous décidez de ce qui passe par la clé : tout, seulement les sites de votre liste, ou tout sauf ces sites, par exemple celui de votre banque.
- **[Pas de clé](docs/start/no-key.md).** Ouvrez certains sites directement, rétablissez les messages [Telegram](docs/start/telegram.md), ou utilisez Cloudflare WARP, des serveurs publics ou Tor (si Tor Browser est installé).
- **[Pourquoi un site ne s’ouvre pas](docs/start/site-does-not-open.md).** La cause probable et ce qui peut aider, même là où [seuls les sites autorisés s’ouvrent](docs/start/allowed-sites-only.md).
- **[Votre propre serveur](docs/start/own-server.md).** Louez-en un sous Debian ou Ubuntu. L’application vous montre d’abord chaque changement, puis configure le serveur.
- **Téléphone et famille.** [Android](docs/start/phone-android.md), [iPhone](docs/start/phone-iphone.md), [l’application sur une clé USB](docs/start/without-internet.md) et [votre internet pour un proche](docs/start/help-relatives.md), si votre fournisseur d’accès laisse d’autres personnes se connecter à votre ordinateur.
- **[Ça ne fonctionne pas ?](docs/start/it-does-not-work.md)** Cherchez votre message et voyez sur quoi cliquer.

### Trouver des proxys qui fonctionnent

- **[Collecter](docs/start/find-free-proxies.md).** 112 listes publiques sont activées dès le départ. Ajoutez [votre propre liste](docs/start/check-my-list.md) et des proxys payants.
- **Vérifier.** Le temps de réponse, le pays et la raison de chaque échec, grâce à de vraies requêtes vers des sites que vous avez le droit de tester. La vérification peut aussi être programmée, sur un ordinateur ou un NAS.
- **[Utiliser](docs/start/one-address.md).** Une seule adresse, `127.0.0.1:8899`, accepte HTTP et SOCKS5 et change de proxy pour vous. Export en TXT, CSV ou JSON.
- **[Automatiser](docs/start/api-mcp-n8n.md).** Scripts, agents IA et n8n.

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Tableau des résultats de Proxy Workbench avec le temps de réponse et le résultat de la vérification de chaque proxy" width="900"></a>

*Résultats d’une vérification de proxys. Cliquez sur la capture d’écran pour découvrir l’interface avec des données d’exemple.*

<a id="download"></a>

## Télécharger la version 4.0.0

Rien d’autre à installer sur Windows et Mac. À la première connexion à des sites bloqués, l’application télécharge un composant depuis GitHub, environ 20 Mo. C’est une mise à jour ? [Enregistrez une copie de vos données](docs/storage.md#copy-a-workspace-in-desktop) d’abord.

> **Les fichiers Mac et Windows de la version 4.0.0 n’ont pas de signature d’éditeur.** Windows et macOS vous en avertiront. Vérifiez d’abord que personne n’a remplacé le fichier : son SHA-256, une empreinte de 64 caractères, doit être le même que sur sa ligne dans [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **N’ouvrez pas le fichier** si la somme de contrôle est absente ou différente. Une somme de contrôle identique ne confirme pas l’identité de l’éditeur. [Que faire si votre système affiche un avertissement](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>Comment vérifier le SHA-256</summary>

Mettez le nom du fichier à la place de `FILE`.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

</details>

Prenez le premier fichier de votre ligne. **À propos de ce Mac**, dans le menu Apple, indique la puce ou le processeur.

| Système | Télécharger |
| --- | --- |
| Windows (x64, presque tous les PC) | [Programme d’installation](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [ZIP portable](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| Mac, puce Apple (M1 et plus récentes) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| Mac, processeur Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| Android 10+ (ARM64, la plupart des téléphones) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) · [ARMv7](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-armv7.apk) · [x86-64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-x86_64.apk) |
| Linux | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Linux, Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Installation](docs/manual.en.md#install) |

[Tous les fichiers](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Code source](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

## Ce que l’application ne promet pas

- Aucune méthode n’ouvre tous les réseaux. Là où seuls les sites autorisés s’ouvrent, tout dépend de l’adresse du serveur, de la région et de l’opérateur.
- Le projet n’a pas de serveurs et ne vend pas de clés. Les serveurs publics et les proxys gratuits sont tenus par des inconnus : quand vous passez par eux, ne saisissez jamais de mots de passe et n’allez jamais sur le site de votre banque.
- Ce n’est pas de l’anonymat. Le propriétaire d’un serveur voit quels sites vous visitez, et un hébergeur sait en général qui loue le serveur.
- Une vérification réussie vaut pour ce site, à ce moment-là.
- Les lois sur les VPN et les sites bloqués diffèrent d’un pays à l’autre et changent. Renseignez-vous d’abord sur celles qui vous concernent.
- Tout n’a pas été testé sur de vrais réseaux, et l’application Android ne l’a jamais été sur de vrais téléphones. Les résultats à ce jour, en russe : [proxys](https://davidvoitenko.github.io/proxy-workbench/roadmap.html), [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel).

## Confidentialité

Pas de compte, pas de statistiques d’utilisation, pas de rapports de plantage automatiques. Les clés et les résultats restent sur votre ordinateur.<br>
Les sites, les serveurs et les proxys auxquels vous vous connectez voient vos requêtes. [En savoir plus](docs/privacy.md)

## Pour les développeurs

- **[API](docs/api.md).** Lancez des vérifications et lisez les résultats par HTTP, en local.
- **[MCP](docs/mcp-status.md).** Un serveur local pour les agents IA, en lecture seule par défaut.
- **[n8n](docs/n8n.md).** Les nœuds communautaires `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** La vérification, l’API et la passerelle pour un serveur ou un NAS.
- **[Ligne de commande](docs/guide.md).** `proxy-workbench --help` avec le paquet Python, `proxy-workbench-cli --help` sous Windows si vous l’ajoutez au PATH pendant l’installation.

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## Contribuer

Vous découvrez le projet ? Choisissez une tâche marquée [good first issue](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). Chacune indique les fichiers concernés et comment vérifier le résultat. Les questions et les idées sont les bienvenues dans les [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), en anglais ou en russe. La marche à suivre est dans [CONTRIBUTING.md](CONTRIBUTING.fr.md).

Merci à toutes les personnes qui ont aidé :

[![Contributeurs](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## Licence

[MIT](LICENSE). L’application Android a sa propre licence, [GPL-3.0](native/android-vpn/LICENSE).

[Historique des versions](CHANGELOG.md) · [Projets à venir](docs/next.fr.md)
