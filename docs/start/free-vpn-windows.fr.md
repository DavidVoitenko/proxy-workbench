---
layout: guide
lang: fr
title: "VPN gratuit pour Windows sans inscription"
description: "Installez Proxy Workbench sur Windows 10 ou 11 sans compte ni pub, vérifiez le fichier et connectez-vous en un seul clic."
entrance: open
order: 61
---

# VPN gratuit pour Windows sans inscription

[English](free-vpn-windows.md)

Proxy Workbench est un VPN gratuit et open source pour Windows 10 et 11 (64 bits) sans compte, sans pub et sans pièce d’identité. Cliquez sur **Se connecter** : l’application cherche un serveur ou un proxy qui fonctionne tout en laissant vos réglages de navigateur faciles à rétablir.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.fr.html">Télécharger Proxy Workbench</a></p>

## Comment se connecter sur Windows

1. Ouvrez **Paramètres → Système → Informations système → Type du système**. Sur la [page de téléchargement](https://proxyworkbench.com/download.fr.html), choisissez le fichier contenant `windows-x64` pour un processeur x64. Pour ARM, choisissez `windows-arm64` s’il est proposé dans cette version. Windows 11 sur ARM peut aussi exécuter la version x64 grâce à l’émulation ; ce n’est pas le cas de Windows 10 sur ARM.
2. [Vérifiez la somme de contrôle SHA-256](../program/download-warnings.md) de ce fichier précis. Lancez l’installateur dont le nom se termine par `setup.exe` depuis votre propre compte Windows. Gardez le dossier proposé. L’installation ne demande pas de droits d’administrateur. Vous pouvez aussi [installer en une commande](connect.fr.md#one-command).
3. Ouvrez Proxy Workbench, choisissez **Internet** à gauche et cliquez sur **Se connecter**.
4. Lisez le premier message sur les serveurs gratuits : des inconnus les gèrent et voient les sites que vous ouvrez. Cliquez sur **Compris, se connecter**, ou sur **Seulement sans serveurs d’inconnus** pour les éviter.
5. Attendez **Vous êtes connecté** ou **Activé, sans serveur**. Pour les applications hors du navigateur, activez [**Tout l’ordinateur**](whole-computer.fr.md). Cliquez sur **Se déconnecter** quand vous avez terminé.

Les serveurs gratuits appartiennent à des inconnus : pratiques pour les pages publiques et la vidéo, mais pas pour les mots de passe, la banque ni les documents de travail ([Est-ce sûr ?](is-it-safe.fr.md)). Le code source est ouvert sous licence AGPL-3.0-only.

## Pourquoi Windows SmartScreen avertit-il au sujet de l’installateur ?

SmartScreen peut afficher « Éditeur inconnu » pour un programme non signé. Si la somme de contrôle correspond, que vous faites confiance à la source et que le seul avertissement concerne un éditeur inconnu, choisissez **Informations complémentaires → Exécuter quand même**. Si votre antivirus signale une menace précise, arrêtez-vous et [vérifiez l’avertissement](../program/download-warnings.md). Gardez votre protection activée.

## Comment lancer le fichier ZIP sans installer

Choisissez **Extraire tout** et ouvrez `proxy-workbench-gui.exe` dans le dossier extrait. Gardez tous les fichiers ensemble, y compris l’archive Mihomo. Si vous ouvrez le programme directement depuis le ZIP, il vous demande d’abord d’extraire les fichiers. Par défaut, la version ZIP et l’application installée partagent les données de l’utilisateur Windows courant dans `%LOCALAPPDATA%\proxy-workbench`. Un autre utilisateur peut se connecter à son propre compte Windows pour disposer d’un profil distinct.

Vous voulez garder les données à côté du programme ? Avant le premier lancement, extrayez le ZIP dans un dossier local privé hors de OneDrive. Ouvrez PowerShell dans ce dossier et exécutez `.\proxy-workbench-cli.exe --portable`. Ce dossier contient alors aussi vos réglages : gardez-le privé. Si OneDrive stocke vos fichiers uniquement en ligne, téléchargez l’archive ZIP complète et extrayez-la de nouveau dans un dossier local vide.

## Comment mettre à jour ou désinstaller

Fermer l’onglet du navigateur laisse l’application active. Enregistrez votre travail et cliquez sur **Se déconnecter** avant de mettre à jour. Si l’installateur demande de fermer l’application, **Yes** poursuit la mise à jour et **No** laisse l’application tourner. Vous pouvez aussi choisir **Démarrer → Quit Proxy Workbench**. Attendez la fin des commandes éventuellement lancées dans des terminaux ouverts.

Lors de la désinstallation depuis **Paramètres → Applications**, choisissez **No** lorsqu’on vous propose de supprimer les données si vous voulez conserver vos serveurs et réglages. Pour les supprimer aussi, [rétablissez d’abord les réglages de votre ordinateur et supprimez vos données](remove-the-app.fr.md). Pour une copie issue du ZIP, vous pouvez ensuite supprimer le dossier extrait.

## Cela fonctionne-t-il sur Windows 7 ou avec Smart App Control ?

Un ancien PC sous Windows 7 peut utiliser une connexion partagée par un ordinateur plus récent sur le même réseau domestique ([guide Windows 7](windows-7.fr.md)). Si Smart App Control bloque l’application non signée, gardez la protection activée et utilisez un autre ordinateur ou un [téléphone Android](phone-android.fr.md).

## Puis-je faire passer un seul programme Windows par le VPN ?

Oui. Dans **Toutes les méthodes et réglages → Choisir les sites passant par la connexion → Programmes**, choisissez **Seulement ces programmes via le VPN**, ajoutez le programme et activez **Tout l’ordinateur, tous les programmes (VPN)** ([détails](one-program.fr.md)).

## Si ça n’a pas marché

- **L’antivirus supprime un fichier commençant par `mihomo-`.** Vérifiez [le nom du fichier et l’avertissement](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Gardez l’antivirus activé.
- **Seul le navigateur utilise le VPN.** Activez [**Tout l’ordinateur**](whole-computer.fr.md) et confirmez la demande d’autorisation de Windows.
- **Après une mise en veille ou un changement de Wi-Fi.** Attendez que le réseau se reconnecte et vérifiez l’état sous **Internet**. Si le réseau demande une connexion via un portail, suivez les instructions de l’application. Gardez le coupe-circuit activé pendant le dépannage.
- **Plus d’internet après un plantage ou une coupure de courant.** Lorsque vous fermez votre session, redémarrez ou éteignez l’ordinateur, l’application remet elle-même l’ancien proxy en place. Après un plantage ou une coupure de courant, rouvrez la même copie sous le même compte Windows : elle essaiera de restaurer le proxy précédent pour votre connexion. Si elle affiche un avis de rétablissement, cliquez sur **Vérifier le rétablissement** et contrôlez les réglages avant de cliquer sur **Restaurer les paramètres précédents**. Si un autre programme a modifié le proxy, ouvrez [Rétablir Internet après un VPN](fix-internet.fr.md) et cliquez sur **Examiner** : cela ne modifie rien. Vous n’avez plus l’application ? Dans Windows, ouvrez **Paramètres → Réseau et Internet → Proxy → Utiliser un serveur proxy**. Si l’adresse indiquée est `127.0.0.1`, désactivez le proxy.
- **L’application ne démarre pas avec Windows.** Réactivez [le démarrage à l’ouverture de session](../program/windows-login.md) dans l’application, même si vous l’aviez désactivé dans le Gestionnaire des tâches.
- **Proxy professionnel et IPv6.** Laissez les réglages de votre entreprise et l’IPv6 tels quels. Si une stratégie ou un script de configuration contrôle le proxy, demandez à votre administrateur comment utiliser un VPN sur ce réseau.
- **Les sites s’ouvrent dans Windows, mais échouent dans WSL 2.** Sur Windows 11 build 22621 ou ultérieur, vous pouvez [appliquer les réglages WSL 2](fix-internet.fr.md#4-wsl-2-et-docker) séparément et revenir en arrière avec **Annuler**. Enregistrez votre travail et redémarrez WSL après chaque modification.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
