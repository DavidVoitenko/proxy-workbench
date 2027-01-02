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

Proxy Workbench peut ouvrir un fichier `.conf` directement depuis la fenêtre grâce au bouton **J’ai un fichier .conf** dans l’onglet **Internet** (compatible avec WireGuard et AmneziaWG), par collage de texte ou en enregistrant un profil temporaire dans NetworkManager.

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html) et [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Cliquez sur **J’ai un fichier .conf**, puis choisissez votre fichier `.conf` ou déposez-le dans la zone prévue.
3. Vérifiez le pays (lorsqu’il est détecté hors ligne ou à partir du nom du fichier) et l’adresse du serveur. Le propriétaire de ce serveur verra quels sites vous ouvrez. Les clés restent masquées et ne sont jamais écrites dans le journal. Si le fichier contient une erreur, l’application l’explique en termes simples.
4. Cliquez sur **Se connecter** pour enregistrer le serveur et vous connecter selon la procédure habituelle, ou sur **Juste ajouter** pour le garder dans votre liste pour plus tard.
5. Attendez le message **Vous êtes connecté**. Pour faire aussi passer les applications hors navigateur par WireGuard, ouvrez **Toutes les méthodes et réglages** et activez **Tout l’ordinateur** (voir [Choisir ce qui passe par le VPN](whole-computer.fr.md)).
6. Cliquez sur **Se déconnecter** quand vous voulez retrouver votre connexion normale.

Si vous préférez coller le texte à la main, ouvrez **J’ai déjà un proxy**, collez le contenu du fichier (les sections `[Interface]` et `[Peer]`), puis cliquez sur **Vérifier et se connecter**. Depuis un terminal, vous pouvez aussi lire le fichier une fois avec `proxy-workbench unblock add --file tunnel.conf`.

## Mode NetworkManager natif (sans coller les clés)

Si vous voulez que NetworkManager gère le tunnel sous Linux sans coller de clés dans un champ texte, lancez Desktop avec `PROXY_WORKBENCH_HOST_VPN=1` (il faut NetworkManager, `nmcli`, `busctl` avec JSON et PyGObject). Désactivez l’accès LAN à la passerelle, ouvrez **Passerelle → WireGuard temporaire**, saisissez le chemin complet vers votre fichier `.conf` (droits `0400` ou `0600`), puis cliquez sur **Vérifier l’enregistrement → Enregistrer le profil** et **Vérifier la connexion → Connecter le VPN**. Toutes les exigences : [guide du profil WireGuard](../vpn/wireguard-profile.md) (en russe).

## Si ça n’a pas marché

- **Le texte n’est pas reconnu.** Vérifiez que vous avez copié entièrement `[Interface]` (`PrivateKey`, `Address`) et `[Peer]` (`PublicKey`, `Endpoint`).
- **Tout l’ordinateur est masqué sur Linux.** Installez `polkit` (`pkexec`) et redémarrez Proxy Workbench.
- **WireGuard temporaire refuse le fichier.** Lancez `chmod 600 file.conf`, désactivez l’accès LAN à la passerelle et retirez les commandes `PreUp`/`PostUp` ou les champs AmneziaWG. Pour AmneziaWG, suivez les étapes de l’onglet **Internet** ci-dessus.
- **Gardez vos clés privées.** N’envoyez jamais un fichier `.conf` ni ses clés dans un chat ou un rapport public.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
