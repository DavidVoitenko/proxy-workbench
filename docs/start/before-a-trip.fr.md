---
layout: guide
lang: fr
title: "Se préparer avant un voyage"
description: "Enregistrez l’application, une réserve de serveurs et des fichiers hors ligne tant que votre connexion habituelle fonctionne."
entrance: open
order: 35
---

# Se préparer avant un voyage

[English](before-a-trip.md)

Vous partez en voyage là où la page de téléchargement ou vos serveurs habituels risquent d’être bloqués : vous voulez donc préparer l’application et des serveurs qui fonctionnent avant le départ.

1. Mettez à jour Proxy Workbench sur votre ordinateur et sur votre téléphone Android tant que vous avez une connexion normale. Enregistrez l’installateur sur une clé USB ou sur votre téléphone depuis la [page de téléchargement](https://proxyworkbench.com/download.fr.html) et [comparez sa somme de contrôle](../program/download-warnings.md).
2. Ouvrez **Internet → Pays** (sur Android : **Pays**), vérifiez quelques pays qui pourraient vous servir et touchez l’étoile sur les serveurs qui fonctionnent pour que l’application les essaie en premier ([Choisir un pays](choose-country.fr.md)).
3. Constituez une réserve sur un Wi-Fi normal : ouvrez **Toutes les méthodes et réglages → Savoir pourquoi un site ne s’ouvre pas** et cliquez sur **Préparer** (sur Android : dans la section Réseaux restreints, touchez **Préparer**). L’application enregistre à l’avance des serveurs qui fonctionnent ([Seuls les sites autorisés s’ouvrent](allowed-sites-only.fr.md)).
4. Si vous avez votre propre serveur, ajoutez-le sous **J’ai déjà un proxy** et vérifiez qu’il se connecte ([Connecter son serveur](i-have-a-key.fr.md)). Les serveurs gratuits apparaissent et disparaissent et ne sont pas sûrs pour les mots de passe ou la banque.
5. Créez un fichier de sauvegarde `.pwopen` hors ligne dans **Toutes les méthodes et réglages → Partager l’application → GitHub ne s’ouvre pas ? → Transmettre sans Internet → Créer un fichier**, et notez le mot de passe à part sur papier ([Transmettre l’application sans internet](without-internet.fr.md)).
6. Si vous voulez une protection automatique sur le Wi-Fi des cafés et des hôtels, ouvrez **Toutes les méthodes et réglages → Réseaux inconnus** et activez **Activer le VPN sur les réseaux que je n’ai pas marqués comme les miens**. Avant de partir, vérifiez les règles locales ([Un VPN est-il légal là où vous vivez ?](is-vpn-legal.fr.md)).

Proxy Workbench ne prépare pas encore un pack de voyage en un clic pour un pays choisi : ces étapes réunissent donc les mêmes éléments à la main.

## Si ça n’a pas marché

- **La réserve est vide ou dépassée.** Lancez de nouveau **Préparer** sur un Wi-Fi normal avant de partir et autorisez une fois les serveurs gratuits si vous comptez les utiliser.
- **La page de téléchargement ne s’ouvre pas à l’arrivée.** Installez l’application depuis votre clé USB ou votre fichier `.pwopen`, ou partagez-la depuis un deuxième appareil en Wi-Fi ([Transmettre l’application sans internet](without-internet.fr.md)).
- **Votre destination limite l’usage des VPN.** Vérifiez d’abord la législation locale et gardez l’application éteinte là où c’est nécessaire ([Un VPN est-il légal là où vous vivez ?](is-vpn-legal.fr.md)).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
