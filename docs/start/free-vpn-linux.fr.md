---
layout: guide
lang: fr
title: "VPN gratuit pour Linux sans inscription"
description: "Lancez l’AppImage sans FUSE, installez avec pipx, affichez une icône dans la barre d’état sur Wayland et rétablissez les réglages de proxy sous GNOME et KDE Plasma."
entrance: open
order: 64
---

# VPN gratuit pour Linux sans inscription

[English](free-vpn-linux.md)

Vous pouvez lancer Proxy Workbench sans compte ni installation. Sur Ubuntu, Debian, Fedora, Arch Linux, Linux Mint et openSUSE, commencez par l’AppImage. Un navigateur suffit pour ouvrir l’interface.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.fr.html">Télécharger Proxy Workbench</a></p>

## Lancer l’AppImage sans FUSE

1. Choisissez le fichier adapté à votre processeur sur la [page de téléchargement](https://proxyworkbench.com/download.fr.html). Exécutez `uname -m` pour vérifier : prenez x86_64 pour `x86_64` ou ARM64 pour `aarch64`.
2. Enregistrez-le dans un dossier qui vous appartient et où vous pouvez écrire. Les exemples utilisent le nom `Workbench.AppImage`. Comparez le résultat de `sha256sum Workbench.AppImage` avec la somme de contrôle publiée pour votre téléchargement.
3. Ouvrez un terminal dans ce dossier et exécutez ces commandes avec votre compte habituel.

```sh
chmod u+x Workbench.AppImage
APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
```

La première commande n’est nécessaire qu’une seule fois. La seconde décompresse le programme pour ce lancement. Si FUSE est disponible, vous pouvez ouvrir le fichier directement. Vos données restent juste à côté, dans `Workbench.AppImage.profile`. Gardez les deux noms si vous déplacez cet ensemble.

Vous préférez une installation ? Essayez l’[installation en une commande](connect.fr.md#one-command). Avec Python 3.11 ou plus récent et pipx, exécutez `pipx install proxy-workbench`, puis `proxy-workbench`.

## Se connecter et rétablir les réglages

1. Sous **GNOME**, lancez l’application normalement. Utilisez un compte ordinaire autorisé à modifier les réglages GNOME. L’AppImage a besoin des commandes `gsettings` et `gdbus`.
2. Sous **KDE Plasma**, le proxy système est désactivé au départ. Pour l’activer, quittez complètement l’application et lancez-la avec la commande ci-dessous. Avec pipx, utilisez `PROXY_WORKBENCH_SYSTEM_PROXY=1 proxy-workbench`.

   ```sh
   PROXY_WORKBENCH_SYSTEM_PROXY=1 APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
   ```

3. Ouvrez **Internet** et cliquez sur **Se connecter**. Lisez l’avertissement. Pour utiliser uniquement vos propres serveurs, choisissez **Seulement sans serveurs d’inconnus**. Les personnes qui gèrent les serveurs gratuits peuvent voir les sites visités et les données non chiffrées. [Lire les risques](is-it-safe.fr.md).
4. **Se déconnecter** rétablit les réglages précédents. Sous KDE, omettez `PROXY_WORKBENCH_SYSTEM_PROXY=1` au prochain lancement pour laisser cette option désactivée.

Le proxy système concerne uniquement les applications qui suivent les réglages HTTP et HTTPS du bureau. Les exceptions de sites restent en place. Les autres applications et les requêtes DNS peuvent encore passer en direct. KDE a besoin du dossier `~/.config` habituel, sans proxy déjà configuré ni règle administrateur. Redémarrez toute application qui utilise encore l’ancienne adresse.

Après un plantage, un processus séparé essaie de rétablir vos réglages. Si un avertissement reste affiché, rouvrez la même copie avec le même compte. Pour une connexion établie via **Passerelle**, choisissez **Vérifier le rétablissement** si le bouton s’affiche, puis **Restaurer les paramètres précédents**. L’application conserve vos modifications manuelles. Vérifiez-les dans les réglages réseau du bureau.

## Tout l’ordinateur et mise en veille

Pour les outils en terminal et les applications ayant leurs propres réglages, ouvrez **Internet → Toutes les méthodes et réglages → [Tout l’ordinateur](whole-computer.fr.md)** et confirmez la demande système. Il vous faut `pkexec` et une fenêtre polkit. Lancez l’application de bureau avec votre compte habituel. Si un autre VPN est présent, vérifiez son état avant de basculer.

Vérifiez la connexion après une sortie de veille ou un changement de Wi-Fi. Pour être protégé en cas de coupure, activez à l’avance **Rester hors ligne si la connexion est perdue**. Sur un serveur sans écran, commencez par l’[essai de cinq minutes](linux-whole-system.fr.md). Pour un fichier WireGuard, consultez [WireGuard sur Linux avec une fenêtre](wireguard-linux-window.fr.md).

## Faire passer une seule application par le VPN

Dans les réglages de routage, choisissez **Programmes → Seulement ces programmes via le VPN**, ajoutez le fichier du programme et activez **Tout l’ordinateur**. Dans le terminal, passez `--device --only-app /path/to/program`. Les autres applications et leurs requêtes DNS passent en direct. [Lire comment choisir les applications](whole-computer.fr.md#seulement-certains-programmes).

## Icône de barre d’état sur Wayland

Si vous souhaitez afficher l’icône, installez avec `pipx install --system-site-packages 'proxy-workbench[tray]'`. Cela permet à l’application d’utiliser les bibliothèques Python du système. Il vous faut GTK 3, PyGObject, AppIndicator et un panneau compatible StatusNotifier. Dans **Fonctionnement**, sélectionnez **Afficher l’icône de la barre d’état système** et cliquez sur **Appliquer**. Sans panneau compatible, rouvrez l’interface avec le même fichier ou la même commande.

## Mettre à jour ou désinstaller

- Avant de mettre à jour, déconnectez-vous et quittez l’application. Sauvegardez ensemble l’AppImage et son dossier `.profile`. Pour mettre à jour dans un dossier séparé, utilisez les [commandes qui vérifient les deux copies](../program/portable.md#manage-a-linux-appimage-without-a-python-installation). Pour une installation pipx classique, exécutez `pipx upgrade proxy-workbench`.
- Avant de désinstaller, [rétablissez les réglages de votre ordinateur](remove-the-app.fr.md). Supprimez ensuite l’AppImage ou exécutez `pipx uninstall proxy-workbench`. Si vous avez utilisé l’installation en une commande, exécutez `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall`. Vous pouvez conserver les données séparément.

## Si ça n’a pas marché

- **L’AppImage ne s’ouvre pas.** Vérifiez l’espace libre et l’autorisation d’exécuter des fichiers dans le dossier de l’application et dans le dossier temporaire. Pour un contrôle hors ligne, exécutez `APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage doctor --json --api-port 0 --gateway-port 0`.
- **Seuls les noms de sites échouent.** Vérifiez quel service gère le DNS. Utilisez `resolvectl status` pour systemd-resolved ou `nmcli device show` pour NetworkManager. Ces commandes affichent seulement l’état. Gardez la sortie complète privée.
- **Les serveurs gratuits coupent souvent.** Pour un usage régulier, vous pouvez connecter [votre propre serveur](own-server.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
