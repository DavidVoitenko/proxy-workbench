---
layout: guide
lang: fr
title: "Note pour les journalistes"
description: "Ce qu’un VPN protège, ce qu’il ne cache pas et quand utiliser Tor Browser à la place."
entrance: open
order: 4.3
---

# Note pour les journalistes

[English](for-journalists.md)

Vous travaillez avec des sources sensibles ou des sites bloqués et devez savoir ce qu’un VPN protège, ce qu’il expose et quand vous avez besoin de Tor.

1. Gardez à l’esprit les limites d’un VPN. Un VPN transfère la confiance de votre fournisseur d’accès vers le propriétaire du serveur. N’utilisez jamais de serveurs gratuits d’inconnus pour des sources, des brouillons, des comptes ou des mots de passe ([Est-ce sûr ?](is-it-safe.fr.md)). Votre fournisseur peut toujours détecter un VPN, et tout site où vous vous connectez connaît toujours votre compte.
2. Pour un usage quotidien, privilégiez [votre propre serveur](own-server.fr.md). Lorsqu’aucun serveur unique ne doit voir à la fois votre adresse et vos sites, choisissez la protection **Double** ou **Cloisonnée** (**Internet → Toutes les méthodes et réglages → Protection : normale, cloisonnée ou double** sur ordinateur ; **Plus → Protection** sur Android ; voir [Double protection](../vpn/double-protection.md)). Sur ordinateur, activez **Tout l’ordinateur** avec le coupe-circuit ([Choisir ce qui passe par le VPN](whole-computer.fr.md)).
3. Si vous devez protéger votre identité, renseignez-vous sur ce que Tor Browser peut et ne peut pas cacher. Les sites peuvent reconnaître un navigateur ordinaire grâce à ses cookies et ses réglages, même via un VPN ou Tor. Téléchargez [Tor Browser](https://www.torproject.org/download/) et lisez le [manuel de Tor Browser](https://tb-manual.torproject.org/). Proxy Workbench peut aussi utiliser **Via Tor** avec des ponts quand les méthodes rapides échouent ([Tor et WARP](../vpn/tor-and-warp.md)), bien qu’un réseau puisse tout de même repérer Tor.
4. Réduisez la visibilité sur le téléphone si l’icône VPN crée un risque. Sur Android, ouvrez **Plus → Une application qui passe inaperçue** pour obtenir une icône et un nom neutres (Calculatrice, Notes, Météo ou Horloge), le verrouillage de l’application ou **Tout effacer**. Android affiche toujours le vrai nom dans les réglages système et l’icône VPN dans la barre d’état pendant la connexion.
5. Partagez l’application hors ligne si les téléchargements sont bloqués. Suivez les étapes pour le Wi-Fi local ou un fichier `.pwopen` chiffré sur une clé USB ([Transmettre l’application sans internet](without-internet.fr.md)).

## Si quelque chose a mal tourné

Arrêtez d’envoyer des données sensibles. Évitez de publier des détails sensibles sur GitHub, car vos messages et vos étoiles restent visibles à côté du nom de votre compte. Si vous avez saisi des identifiants sur le serveur d’un inconnu ou vu une [erreur de certificat](certificate-error.fr.md), suivez les étapes de récupération dans [Est-ce sûr ?](is-it-safe.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
