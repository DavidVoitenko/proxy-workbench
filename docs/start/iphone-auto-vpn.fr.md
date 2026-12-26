---
layout: guide
lang: fr
title: "Démarrage automatique du VPN sur iPhone : Wi-Fi inconnu et applications choisies"
description: "Comment activer automatiquement un VPN sur iPhone avec Raccourcis, Connexion à la demande, et ce que prend en charge notre générateur de profil de configuration."
entrance: open
order: 14.1
---

# Démarrage automatique du VPN sur iPhone : Wi-Fi inconnu et applications choisies

[English](iphone-auto-vpn.md)

Sans ordinateur, votre iPhone peut activer le VPN automatiquement quand vous ouvrez une application choisie ou quittez votre Wi-Fi domestique grâce à l’application **Raccourcis** d’Apple ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) et [Karing](https://apps.apple.com/app/id6472431552). Pour garder le VPN actif en continu, utilisez **Connexion à la demande** d’iOS ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).

## Avec une application choisie

Hiddify n’a pas d’action Raccourcis pour lancer son tunnel depuis l’extérieur de l’application : utilisez donc **Karing**. Connectez-vous d’abord une fois manuellement dans Karing pour qu’iOS enregistre la configuration VPN.

1. Ouvrez **Raccourcis** et allez dans l’onglet **Automatisation**.
2. Touchez **+** et choisissez **App**.
3. Choisissez l’application voulue, gardez **Est ouverte**, sélectionnez **Exécuter immédiatement** et touchez **Suivant**.
4. Touchez **Nouvelle automatisation vide**, recherchez **Karing**, ajoutez son action de bascule VPN et réglez **ON** sur activé.
5. Touchez **OK**. Pour désactiver le VPN à la fermeture de l’application, créez une seconde automatisation avec **Est fermée** et l’interrupteur désactivé.

Sur certaines versions d’iOS, la bascule Karing dans Raccourcis peut ne pas mettre à jour l’état : si cela arrive, touchez directement le bouclier dans Karing.

## Sur un Wi-Fi inconnu

Raccourcis se déclenche sur des réseaux nommés plutôt que sur n’importe quel Wi-Fi inconnu, ciblez donc votre réseau domestique :

1. Dans **Raccourcis**, ouvrez **Automatisation → + → Wi-Fi** ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)).
2. Choisissez votre réseau domestique, sélectionnez la déconnexion de ce réseau, choisissez **Exécuter immédiatement** et ajoutez l’action **Karing** pour activer le VPN.
3. Créez une seconde automatisation qui désactive **Karing** lorsque vous vous connectez à votre réseau domestique.

Pour garder le VPN connecté tout le temps, ouvrez **Réglages → VPN**, touchez le « i » à côté de **Karing** et activez **Connexion à la demande** (ou **Always keep connected** dans Karing).

Si le VPN se réactive tout seul et que vous voulez l’arrêter, voyez [Comment désactiver ou supprimer n’importe quel VPN](turn-off-vpn.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
