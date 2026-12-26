---
layout: guide
lang: fr
title: "WireGuard sur Linux avec une fenêtre"
description: "Connectez votre fichier .conf WireGuard ou AmneziaWG dans la fenêtre Proxy Workbench sur Linux."
entrance: expert
order: 37
---

# WireGuard sur Linux avec une fenêtre

[English](wireguard-linux-window.md)

Vous avez un fichier `.conf` WireGuard sur Linux et vous voulez vous connecter depuis la fenêtre Proxy Workbench au lieu de lancer `wg-quick` à la main.

Proxy Workbench gère déjà deux façons d’utiliser un fichier `.conf` sur Linux : le coller dans la fenêtre **Internet** (compatible avec WireGuard et AmneziaWG), ou enregistrer un profil temporaire dans NetworkManager.

1. Ouvrez Proxy Workbench sur Linux et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html) et [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Ouvrez votre fichier `.conf` dans un éditeur de texte et copiez tout son contenu (`[Interface]` et `[Peer]`). Si vous préférez lire le fichier une fois depuis un terminal, lancez `proxy-workbench unblock add --file tunnel.conf` et passez l’étape 3.
3. Cliquez sur **J’ai déjà un proxy**, collez le contenu dans le champ et cliquez sur **Vérifier et se connecter**.
4. Attendez le message **Vous êtes connecté**. Pour faire aussi passer les applications hors navigateur par WireGuard, ouvrez **Toutes les méthodes et réglages** et activez **Tout l’ordinateur** (voir [Choisir ce qui passe par le VPN](whole-computer.fr.md)).
5. Cliquez sur **Se déconnecter** quand vous voulez retrouver votre connexion normale.

## Mode NetworkManager natif (sans coller les clés)

Si vous voulez que NetworkManager gère le tunnel sous Linux sans coller de clés dans un champ texte, lancez Desktop avec `PROXY_WORKBENCH_HOST_VPN=1` (il faut NetworkManager, `nmcli`, `busctl` avec JSON et PyGObject). Désactivez l’accès LAN à la passerelle, ouvrez **Passerelle → WireGuard temporaire**, saisissez le chemin complet vers votre fichier `.conf` (droits `0400` ou `0600`), puis cliquez sur **Vérifier l’enregistrement → Enregistrer le profil** et **Vérifier la connexion → Connecter le VPN**. Toutes les exigences : [guide du profil WireGuard](../vpn/wireguard-profile.md) (en russe).

## Si ça n’a pas marché

- **Le texte n’est pas reconnu.** Vérifiez que vous avez copié entièrement `[Interface]` (`PrivateKey`, `Address`) et `[Peer]` (`PublicKey`, `Endpoint`).
- **Tout l’ordinateur est masqué sur Linux.** Installez `polkit` (`pkexec`) et redémarrez Proxy Workbench.
- **WireGuard temporaire refuse le fichier.** Lancez `chmod 600 file.conf`, désactivez l’accès LAN à la passerelle et retirez les commandes `PreUp`/`PostUp` ou les champs AmneziaWG. Pour AmneziaWG, suivez les étapes de l’onglet **Internet** ci-dessus.
- **Gardez vos clés privées.** N’envoyez jamais un fichier `.conf` ni ses clés dans un chat ou un rapport public.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
