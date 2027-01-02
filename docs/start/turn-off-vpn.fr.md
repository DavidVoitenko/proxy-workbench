---
layout: guide
lang: fr
title: "Comment désactiver ou supprimer n’importe quel VPN"
description: "Désactivez ou supprimez un VPN sur iPhone, Android, Windows ou Mac, et retrouvez Internet s’il est coupé."
entrance: both
order: 6
---

# Comment désactiver ou supprimer n’importe quel VPN

[English](turn-off-vpn.md)

Désactiver un VPN le laisse sur l’appareil. Le supprimer l’efface. Dans les deux cas, un abonnement payant continue : voici [comment l’annuler](cancel-vpn-subscription.fr.md). L’appareil vient de votre travail ou de votre école ? Demandez d’abord aux personnes qui le gèrent.

## iPhone et iPad

1. Ouvrez **Réglages → Général → VPN et gestion de l’appareil**.
2. Pour désactiver un VPN, déconnectez-le ici.
3. Pour le supprimer, touchez le « i » à côté, puis **Supprimer le VPN**, et confirmez ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)).
4. Supprimez aussi l’application du VPN : maintenez votre doigt sur son icône, choisissez **Supprimer l’app** et effacez-la ([Apple](https://support.apple.com/en-us/101550)).

## Le VPN de l’iPhone se réactive tout seul

- **Connexion à la demande.** Touchez le « i » à côté du VPN. Si vous voyez **Connexion à la demande**, désactivez-la.
- **L’application.** Une application VPN peut réinstaller le VPN. Désactivez la connexion automatique dans ses réglages ou supprimez l’application.
- **Un profil.** Dans **Réglages → Général → VPN et gestion de l’appareil**, touchez le profil que vous ne voulez plus, puis **Supprimer le profil**, et redémarrez l’iPhone. Les réglages et applications installés avec ce profil sont aussi supprimés ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).

## Android

1. Ouvrez **Paramètres → Réseau et Internet → VPN**. Les noms varient selon les téléphones : si vous ne trouvez pas, cherchez « VPN » dans les paramètres.
2. Touchez la roue dentée à côté du VPN. Désactivez le VPN. Si **VPN permanent** est activé, désactivez-le aussi.
3. Pour le supprimer, touchez **Oublier** ([Google](https://support.google.com/android/answer/9089766)).
4. Il était installé avec une application ? Dans **Google Play**, touchez votre photo de profil, **Gérer les applis et l’appareil**, **Gérer**, choisissez l’application et touchez **Désinstaller** ([Google](https://support.google.com/googleplay/answer/13627402)).

## Windows

1. Pour le désactiver, cliquez sur l’icône réseau dans la barre des tâches et coupez le VPN. Les mêmes VPN se trouvent dans **Paramètres → Réseau et Internet → VPN** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)).
2. Un VPN avec son propre programme : ouvrez **Paramètres → Applications → Applications installées**, trouvez-le, cliquez sur les trois points puis sur **Désinstaller** ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)).
3. Une connexion ajoutée à la main dans Windows peut être supprimée dans PowerShell : `Get-VpnConnection` affiche les noms, `Remove-VpnConnection -Name "le nom"` en supprime une ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)).

## Mac

1. Ouvrez **Réglages Système** et cliquez sur **VPN** à gauche. Désactivez-le avec l’interrupteur.
2. Pour le supprimer, cliquez sur le « i » à côté, puis sur **Supprimer la configuration** ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)). **Connexion à la demande** se trouve sur la même page : désactivez-la si le VPN se réactive.
3. Un profil : **Réglages Système → Général → Gestion de l’appareil**, choisissez-le et supprimez-le ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).
4. L’application : lancez son désinstallateur si elle en a un, sinon glissez-la depuis **Applications** vers la Corbeille ([Apple](https://support.apple.com/en-us/102610)).

## Plus d’Internet après un VPN

Un VPN peut laisser derrière lui un réglage proxy ou DNS. Redémarrez d’abord l’ordinateur, puis regardez ici. Sur un ordinateur professionnel, ces réglages peuvent être volontaires.

- **Windows, proxy.** **Paramètres → Réseau et Internet → Proxy** : cliquez sur **Configurer** à côté de **Utiliser un serveur proxy**, désactivez-le et cliquez sur **Enregistrer**. Faites de même pour **Utiliser un script d’installation** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)).
- **Windows, DNS.** **Paramètres → Réseau et Internet → Wi-Fi** ou **Ethernet**, ouvrez votre réseau, cliquez sur **Modifier** à côté de **Attribution d’IP**, choisissez **Automatique (DHCP)** et cliquez sur **Enregistrer** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)). Notez d’abord les anciennes valeurs.
- **Mac, proxy.** **Réglages Système → Réseau**, votre connexion, **Détails → Proxys** : désactivez les proxys que vous n’avez pas configurés, puis cliquez sur **OK**.
- **Mac, DNS.** Toujours dans **Détails**, puis **DNS** : sélectionnez un serveur que vous n’avez pas ajouté et cliquez sur le bouton moins ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac)).

## Si le VPN était Proxy Workbench

- **Se déconnecter** rétablit les réglages Internet que l’application a modifiés.
- Après un plantage, relancez l’application. Si elle indique que les réglages n’ont pas été rétablis, cliquez sur **Détails**, puis sur **Rétablir les réglages**.
- Vous avez activé le DNS chiffré pour tout l’ordinateur ? Cliquez sur **Rétablir les réglages précédents**.
- Pour tout retirer, suivez [Supprimer l’application](remove-the-app.fr.md).

L’application rétablit uniquement ses propres changements. Ce qu’un autre VPN a laissé doit être retiré à la main, comme indiqué ci-dessus.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
