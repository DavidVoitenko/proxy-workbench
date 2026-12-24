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

Vous avez acheté un proxy et voulez que votre ordinateur ou votre téléphone se connecte à Internet par son intermédiaire, comme avec un VPN. Rien à réécrire : l’application comprend une ligne, un tableau, un e-mail avec « Login : … Password : … » ou un lien Telegram.

**Le bouton qu’il vous faut : Vérifier et se connecter**

## Sur un ordinateur

1. Copiez tout ce que le vendeur vous a envoyé.
2. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la en toute sécurité](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Appuyez sur **J’ai déjà un proxy** et collez dans le champ ce que vous avez copié.
4. Appuyez sur **Vérifier et se connecter**. L’application reconnaît le type de proxy, vérifie que vos sites s’ouvrent et se connecte.
5. Quand le message **Vous êtes connecté** apparaît, regardez le pays. Si le vendeur en a indiqué un et que les sites en voient un autre, l’application vous le signale.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="Le message du vendeur dans le champ, puis le bouton Vérifier et se connecter" width="440">

## Sur un téléphone

- **Android :** dans [Workbench VPN](phone-android.fr.md), touchez **Plus**, puis **Mon serveur ou proxy**. Collez la ligne et touchez **Vérifier et se connecter**.
- **iPhone :** ajoutez le proxy sur l’ordinateur, puis [transférez-le avec un code](phone-iphone.fr.md#3-avec-mon-proxy).

## Une adresse ou plusieurs

- **Plusieurs proxys.** Collez-les tous, un par ligne. L’application utilise le plus rapide et passe au suivant si l’un ne répond plus. Si aucun de vos proxys ne répond, elle vous demande avant d’utiliser un serveur gratuit. Aucun site ne s’ouvre tant que vous n’avez pas répondu.
- **Toujours la même adresse.** Ouvrez **Toutes les méthodes et réglages → Pour les utilisateurs avertis → Mes serveurs**, puis appuyez sur **Utiliser** à côté d’un proxy. L’application le gardera.
- **Une nouvelle adresse à chaque connexion.** Cette solution est faite pour les programmes, pas pour le navigateur : [Une adresse pour mon programme](one-address.fr.md).
- **Vérifier une longue liste sur votre site.** Consultez [Vérifier ma liste](check-my-list.fr.md).

**À savoir.** Le vendeur voit les sites que vous ouvrez. Un proxy ordinaire ne chiffre pas la connexion : votre fournisseur d’accès à Internet et le propriétaire du Wi-Fi les voient aussi.

## Si ça n’a pas marché

- **« Identifiant ou mot de passe incorrect ».** Copiez-les de nouveau. Certains vendeurs n’autorisent l’accès que depuis une adresse Internet que vous avez indiquée dans votre compte sur leur site.
- **Le proxy ne répond pas.** Vérifiez dans votre compte qu’il est payé et activé.
- **L’application demande le type de proxy.** Cherchez HTTP, HTTPS ou SOCKS5 dans le message du vendeur et choisissez le même type.
- **SOCKS4.** Ce type ancien ne fonctionne pas avec le VPN. Demandez au vendeur une adresse SOCKS5.
- **Un site refuse cette adresse.** Beaucoup de personnes utilisent le même proxy. Demandez une autre adresse.

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
