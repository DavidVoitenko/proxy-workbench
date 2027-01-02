---
layout: guide
lang: fr
title: "VPN gratuit pour Mac sans inscription"
description: "Utilisez Proxy Workbench sur macOS (Apple Silicon et Intel) sans compte ni pub, avec prise en charge de Safari et du mode tout le Mac."
entrance: open
order: 62
---

# VPN gratuit pour Mac sans inscription

[English](free-vpn-mac.md)

Proxy Workbench est un VPN gratuit et open source pour macOS (Apple Silicon et Intel) sans compte, sans pub et sans inscription. Par défaut, il règle le proxy système de macOS pour que Safari et les autres navigateurs fonctionnent aussitôt, puis rétablit vos réglages quand vous vous déconnectez.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.fr.html">Télécharger Proxy Workbench</a></p>

## Comment se connecter sur un Mac

1. Téléchargez le fichier `.dmg` pour votre Mac depuis la [page de téléchargement](https://proxyworkbench.com/download.fr.html) (ou installez via le Terminal : `curl -fsSL https://proxyworkbench.com/install.sh | sh`) et vérifiez d’abord sa somme de contrôle SHA-256.
2. Ouvrez l’image disque et glissez Proxy Workbench dans **Applications**.
3. Lancez l’application. Si macOS indique qu’il n’a pas pu vérifier l’application, cliquez sur **OK**, ouvrez **Réglages Système → Confidentialité et sécurité → Sécurité** et cliquez sur **Ouvrir quand même** ([détails](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Choisissez **Internet** à gauche et cliquez sur **Se connecter**. Saisissez votre mot de passe administrateur macOS si le système le demande pour modifier les réglages de proxy.
5. Attendez **Vous êtes connecté** ou **Activé, sans serveur**. Déconnectez-vous depuis l’application ou depuis l’icône de la barre des menus près de l’horloge.

Les serveurs gratuits sont gérés par des inconnus : n’ouvrez pas votre banque en ligne ni vos documents professionnels et ne saisissez pas de mots de passe via ces serveurs ([Est-ce sûr ?](is-it-safe.fr.md)). Pour les programmes qui ignorent le proxy système, activez [**Tout l’ordinateur**](whole-computer.fr.md).

## Pourquoi macOS dit-il qu’il ne peut pas vérifier l’application ?

La version Mac n’a pas encore de signature Apple Developer payante : Gatekeeper affiche donc un avertissement même pour des fichiers authentiques. Ce message ne signifie pas qu’un logiciel malveillant a été détecté. Vérifiez la somme de contrôle SHA-256 sur la page de téléchargement avant d’utiliser **Ouvrir quand même**.

## Cela fonctionne-t-il avec Safari ?

Oui. Dans le mode par défaut **Navigateur et la plupart des programmes**, Proxy Workbench met à jour les réglages de proxy HTTP et HTTPS de macOS ; Safari utilise donc la connexion sans aucune extension de navigateur ([guide Safari sur Mac](safari-mac.fr.md)).

## Puis-je choisir des applications précises pour le VPN sur Mac ?

Non. macOS n’indique pas de façon fiable à l’application quel programme a ouvert une connexion, donc la liste par application est masquée sur Mac. Utilisez plutôt **Tous sauf** ou **Seulement les sites de ma liste** dans **Choisir les sites passant par la connexion** ([détails](whole-computer.fr.md#seulement-certains-sites)).

## Si ça n’a pas marché

- **Safari affiche encore votre ancien pays.** Mettez en pause **Relais privé iCloud** dans les réglages macOS ou activez [**Tout l’ordinateur**](whole-computer.fr.md) ([guide Safari](safari-mac.fr.md)).
- **Le bouton Ouvrir quand même n’apparaît pas.** Lancez d’abord l’application une fois pour que macOS enregistre la tentative ; le bouton reste visible environ une heure.
- **Il n’y a pas de bouton OK.** Vous avez macOS 14 ou une version antérieure. Cliquez sur **Annuler**, puis faites un clic sur l’application dans **Applications** en maintenant la touche Contrôle, choisissez **Ouvrir** et encore **Ouvrir**.
- **Un autre VPN est actif.** Déconnectez d’abord l’autre VPN, ou consultez [Connecté, mais rien ne s’ouvre](connected-but-nothing-opens.fr.md).
- **Plus d’internet après un plantage.** Rouvrez Proxy Workbench pour rétablir les réglages de proxy, ou suivez [Réparer internet après un VPN](fix-internet.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
