---
layout: guide
lang: fr
title: "Spotify avec Proxy Workbench"
description: "Saisissez l’adresse du proxy local dans Spotify sur un ordinateur, ou connectez Spotify sur Android."
entrance: open
order: 25
---

# Spotify avec Proxy Workbench

[English](spotify.md)

Spotify ne s’ouvre pas sur votre réseau, ou vous voulez que seule l’application Spotify pour ordinateur passe par Proxy Workbench.

## Sur un ordinateur

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Cliquez sur **Toutes les méthodes et réglages**, puis sur **Choisir les sites passant par la connexion**.
3. Si vous acceptez que les autres applications utilisent votre connexion habituelle et exposent votre adresse, choisissez **Seulement les programmes que je règle moi-même** et cliquez sur **Enregistrer**. Si d’autres applications ont aussi besoin du VPN, gardez le mode habituel (voir [Un seul programme via le VPN](one-program.fr.md)).
4. Choisissez un **Pays** si besoin. Cliquez sur **Se connecter**.
5. Ouvrez **Détails** et copiez l’**Adresse locale** (`127.0.0.1` et le numéro de port).
6. Dans l’application Spotify pour ordinateur, ouvrez le menu de votre profil → Paramètres, faites défiler jusqu’à Paramètres proxy, choisissez HTTP ou SOCKS5, saisissez `127.0.0.1` et ce port, puis redémarrez Spotify.

## Sur un téléphone Android

Spotify sur Android n’a pas de champ pour un proxy. Ouvrez [Workbench VPN](phone-android.fr.md), choisissez un pays pris en charge dans **Pays**, puis touchez **Se connecter**.

## Ce que disent les règles de Spotify

La page [Spotify Abuse Detection](https://support.spotify.com/us/article/abuse-detection/) indique que les VPN ou les proxys peuvent déclencher une erreur de protection et demande de les désactiver. Le pays de votre compte est lié au lieu d’inscription et à votre moyen de paiement ([Paramètres de pays ou région Spotify](https://support.spotify.com/us/article/country-region-settings/)). Ne saisissez pas votre mot de passe Spotify ni les informations de votre carte bancaire via des serveurs publics gratuits ([Est-ce sûr ?](is-it-safe.fr.md)).

## Si ça n’a pas marché

- Spotify indique qu’il ne peut pas traiter la demande. Cliquez sur **Un autre serveur** ou essayez [votre propre proxy](own-proxy.fr.md) si une adresse partagée est signalée.
- Aucune section Proxy ou cela ne fonctionne pas. Remettez le proxy de Spotify sur Aucun proxy ou Détection automatique, puis repassez Proxy Workbench sur **Tous** et activez **Tout l’ordinateur** ([Choisir ce qui passe par le VPN](whole-computer.fr.md)).
- Spotify ne fonctionne plus après la fermeture de Proxy Workbench. Remettez les paramètres proxy de Spotify sur Détection automatique ou Aucun proxy lorsque l’application ne tourne pas.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
