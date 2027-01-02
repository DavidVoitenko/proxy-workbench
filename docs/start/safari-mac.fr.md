---
layout: guide
lang: fr
title: "Utiliser Safari sur Mac avec Proxy Workbench"
description: "Faites passer Safari par Proxy Workbench avec le proxy système de macOS, sans extension de navigateur."
entrance: open
order: 41
---

# Utiliser Safari sur Mac avec Proxy Workbench

[English](safari-mac.md)

Vous utilisez Safari sur un Mac et voulez qu’il passe par Proxy Workbench, car notre extension fonctionne dans Chrome et Firefox mais pas dans Safari.

Vous n’avez pas encore l’application ? [Installez-la sur votre Mac](mac.md).

1. Ouvrez Proxy Workbench sur votre Mac, choisissez **Internet** à gauche et cliquez sur **Se connecter**.
2. Attendez le message **Vous êtes connecté** ou **Activé, sans serveur**. Dans le mode par défaut **Navigateur et la plupart des programmes**, Proxy Workbench configure le proxy HTTP et HTTPS de macOS sur votre service réseau actif, et Safari l’utilise automatiquement ([réglages proxy d’Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
3. Si macOS demande votre mot de passe administrateur pour modifier les réglages proxy du réseau, confirmez dans la fenêtre système.
4. Ouvrez Safari et vérifiez l’adresse que voient les sites ([Vérifier la vitesse et l’adresse](check-connection.fr.md)). Quand l’application affiche **Activé, sans serveur**, les sites voient toujours votre propre adresse.
5. Quand vous avez terminé, cliquez sur **Se déconnecter** dans l’application ou depuis la barre des menus du Mac près de l’horloge. Proxy Workbench rétablit les anciens réglages proxy de macOS.

Ne saisissez pas de mots de passe et n’ouvrez pas votre banque sur des serveurs gratuits gérés par des inconnus ([Est-ce sûr ?](is-it-safe.fr.md)).

## Si ça n’a pas marché

- **Safari ignore le proxy ou affiche votre ancien pays.** Vérifiez [Relais privé iCloud](https://support.apple.com/en-us/102602) dans **Réglages Système → Compte Apple → iCloud → Relais privé** et mettez-le en pause pendant que vous utilisez Proxy Workbench, ou activez [**Tout l’ordinateur**](whole-computer.fr.md).
- **Vous voulez vérifier ce que macOS a appliqué.** Dans Safari, ouvrez **Safari → Réglages → Avancé → Proxys → Modifier les réglages** ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
- **Un autre VPN est déjà activé.** Déconnectez-le ou suivez [Garder un autre VPN actif pendant la navigation](../vpn/connection-control.md#keep-another-vpn-on-while-browsing).
- **Plus d’Internet après un plantage.** Rouvrez Proxy Workbench pour qu’il rétablisse les réglages, ou consultez [Rétablir Internet après un VPN](fix-internet.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
