---
layout: guide
lang: fr
title: "Steam Deck : première mise à jour et VPN en mode jeu"
description: "Mettez à jour un Steam Deck neuf via un réseau avec VPN et gardez un VPN WireGuard actif en mode jeu sans modifier SteamOS."
entrance: open
order: 19.5
---

# Steam Deck : première mise à jour et VPN en mode jeu

[English](steam-deck.md)

Un Steam Deck neuf ne parvient pas à télécharger sa première mise à jour sur un réseau restreint, ou votre VPN se coupe quand vous revenez en mode jeu.

## Premier démarrage et mise à jour

L’écran de configuration initiale n’a pas de champ pour un proxy, et un simple partage de connexion Android ignore le VPN. Connectez le Steam Deck à un réseau qui fait déjà passer le trafic par un VPN :

- Un [routeur avec votre propre serveur](home-router.fr.md), ou une [passerelle domestique sous Linux](home-gateway.fr.md).
- Un ordinateur Windows avec Proxy Workbench, **Tout l’ordinateur** activé et le partage de connexion configuré pour le point d’accès (voir [Xbox](xbox.fr.md)).

Selon le [guide de Valve](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28), les modèles LCD sont expédiés en mode stockage batterie : branchez brièvement le chargeur avant d’allumer la console.

## VPN en mode jeu

Ajouter un profil WireGuard en mode bureau le garde dans NetworkManager, sans modifier les fichiers système en lecture seule de SteamOS ([FAQ bureau Steam Deck](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)) :

1. Appuyez sur STEAM → Alimentation → Basculer vers le bureau (le trackpad droit déplace la souris ; STEAM + X ouvre le clavier).
2. Enregistrez un fichier `.conf` WireGuard pour [votre propre serveur](i-have-a-key.fr.md) et copiez-le sur le Steam Deck.
3. Ouvrez Paramètres du système → Connexions (ou Réseau) → + → Importer une connexion VPN, sélectionnez le fichier `.conf` et enregistrez.
4. Cliquez sur Se connecter pour la nouvelle connexion VPN et vérifiez qu’un site s’ouvre dans le navigateur.
5. Double-cliquez sur Revenir en mode jeu sur le bureau. Vérifiez que le VPN reste actif après le changement de mode. Ne supposez pas qu’il survivra à une mise en veille ou à un redémarrage. Pour le désactiver, revenez en mode bureau et déconnectez-le.

Sans serveur personnel, vous pouvez configurer un proxy HTTP/HTTPS manuel dans les paramètres réseau du mode bureau avec l’**Adresse** et le **Port** de [Partager le VPN sur Android](share-from-phone.fr.md) ou d’un ordinateur. Seules les applications qui utilisent le proxy y envoient leur trafic TCP. Les jeux en ligne en UDP peuvent exposer votre adresse.

## Si ça n’a pas marché

- Le VPN a disparu après une mise en veille ou une mise à jour. Passez en mode bureau et reconnectez le profil WireGuard enregistré. N’installez pas d’outils VPN via `pacman`, car les mises à jour de SteamOS effacent les changements au niveau du système.
- Plus d’internet après l’arrêt du partage. Désactivez le proxy manuel dans les paramètres réseau du mode bureau.
- La première mise à jour reste bloquée. Essayez un adaptateur Ethernet filaire relié à un routeur avec VPN, ou un serveur plus proche.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
