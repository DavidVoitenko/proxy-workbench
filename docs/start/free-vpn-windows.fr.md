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

1. Téléchargez l’installateur Windows (ou l’archive portable) depuis la [page de téléchargement](https://proxyworkbench.com/download.fr.html) et comparez sa somme de contrôle SHA-256 avant de l’ouvrir. Vous pouvez aussi utiliser PowerShell : `irm https://proxyworkbench.com/install.ps1 | iex` ([détails en une commande](connect.fr.md#one-command)).
2. Lancez le fichier. Si Windows affiche « Windows a protégé votre ordinateur », cliquez sur **Informations complémentaires** puis sur **Exécuter quand même** ([pourquoi cet avertissement](../program/download-warnings.md#if-your-system-warns-about-a-download)).
3. Ouvrez Proxy Workbench, choisissez **Internet** à gauche et cliquez sur **Se connecter**.
4. Lisez le premier message sur les serveurs gratuits : des inconnus les gèrent et voient les sites que vous ouvrez. Cliquez sur **Compris, se connecter**, ou sur **Seulement sans serveurs d’inconnus** pour les éviter.
5. Attendez **Vous êtes connecté** ou **Activé, sans serveur**. Pour les applications hors du navigateur, activez [**Tout l’ordinateur**](whole-computer.fr.md). Cliquez sur **Se déconnecter** quand vous avez terminé.

Les serveurs gratuits appartiennent à des inconnus : pratiques pour les pages publiques et la vidéo, mais pas pour les mots de passe, la banque ni les documents de travail ([Est-ce sûr ?](is-it-safe.fr.md)). Le code source est ouvert sous licence AGPL-3.0-only.

## Pourquoi Windows SmartScreen avertit-il au sujet de l’installateur ?

La version Windows n’a pas encore de signature d’éditeur payante, donc SmartScreen affiche « Éditeur inconnu » même pour le fichier authentique. Vérifiez d’abord la somme de contrôle SHA-256 sur la page de téléchargement et ne désactivez jamais Smart App Control ni les avertissements de l’antivirus.

## Cela fonctionne-t-il sur Windows 7 ou avec Smart App Control ?

Proxy Workbench ne fonctionne pas sur Windows 7 ; un ancien PC peut toutefois emprunter la connexion d’un ordinateur plus récent sur le même réseau domestique ([guide Windows 7](windows-7.fr.md)). Smart App Control bloque les applications non signées : gardez-le activé et utilisez un autre ordinateur ou un [téléphone Android](phone-android.fr.md).

## Puis-je faire passer un seul programme Windows par le VPN ?

Oui. Dans **Toutes les méthodes et réglages → Choisir les sites passant par la connexion → Programmes**, choisissez **Seulement ces programmes via le VPN**, ajoutez le programme et activez **Tout l’ordinateur, tous les programmes (VPN)** ([détails](one-program.fr.md)).

## Si ça n’a pas marché

- **L’antivirus supprime `mihomo-`.** C’est le composant réseau open source fourni avec l’application. Suivez [les étapes exactes](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) au lieu de désactiver l’antivirus.
- **Seul le navigateur utilise le VPN.** Activez [**Tout l’ordinateur**](whole-computer.fr.md) et confirmez la demande d’autorisation de Windows.
- **Plus d’internet après un plantage.** Rouvrez Proxy Workbench pour qu’il rétablisse vos réglages de proxy, ou lisez [Réparer internet après un VPN](fix-internet.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
