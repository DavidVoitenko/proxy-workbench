---
layout: guide
lang: fr
title: "Me connecter avec mon proxy"
description: "Collez le message du vendeur. L’application vérifie le proxy sur vos sites, puis se connecte."
entrance: open
order: 4
---

# Me connecter avec mon proxy

[English](own-proxy.md)

Vous avez acheté un proxy ou on vous en a donné un au travail. Pas besoin de remettre le message du vendeur en forme : l’application comprend une ligne, un tableau, un e-mail avec « Login : … Password : … » ou un lien Telegram.

**Le bouton qu’il vous faut : Ajouter et se connecter**

## Sur un ordinateur

1. Copiez tout ce que le vendeur vous a envoyé.
2. Ouvrez Proxy Workbench et choisissez **Internet ouvert** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la en toute sécurité](../download-warnings.md#if-your-system-warns-about-a-download).
3. Appuyez sur **Mon serveur ou proxy** et collez le message.
4. Appuyez sur **Ajouter et se connecter**. L’application reconnaît le type de proxy, vérifie que vos sites s’ouvrent et se connecte.
5. Quand le message **Connecté. Vous pouvez ouvrir des sites** apparaît, regardez le pays. L’application vous prévient s’il ne correspond pas à celui promis par le vendeur.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="Le proxy collé après vérification, avec le pays et le temps de réponse" width="440">

## Sur un téléphone

- **Android :** dans [Workbench VPN](phone-android.fr.md), touchez **Plus**, puis **Mon serveur** et **J’ai un proxy**.
- **iPhone :** ajoutez le proxy sur l’ordinateur, puis [transférez-le avec un code](phone-iphone.fr.md#1-avec-mon-propre-serveur).

## Une adresse ou plusieurs

- **Plusieurs proxys.** Collez-les tous, un par ligne. L’application utilise le plus rapide et passe au suivant si l’un ne répond plus.
- **Toujours la même adresse.** Dans **Toutes les solutions et réglages → Choisir ou vérifier mes clés**, sélectionnez un proxy. L’application le gardera.
- **Une nouvelle adresse à chaque connexion.** Cette solution est faite pour les programmes, pas pour le navigateur : [Une adresse pour mon programme](one-address.fr.md).
- **Vérifier une longue liste sur votre site.** Consultez [Vérifier ma liste](check-my-list.fr.md).

**À savoir.** Le vendeur voit les sites que vous ouvrez. Un proxy classique ne les cache pas non plus à votre réseau.

## Si ça n’a pas marché

- **« Identifiant ou mot de passe incorrect ».** Copiez-les de nouveau. Certains vendeurs autorisent seulement les adresses indiquées dans votre compte.
- **Le proxy ne répond pas.** Vérifiez dans votre compte qu’il est payé et activé.
- **L’application demande le type de proxy.** Cherchez HTTP, HTTPS ou SOCKS5 dans le message du vendeur et choisissez le même type.
- **SOCKS4.** Ce type ancien ne fonctionne pas avec le VPN. Demandez au vendeur une adresse SOCKS5.
- **Un site refuse cette adresse.** Beaucoup de personnes utilisent le même proxy. Demandez une autre adresse.
