---
layout: guide
lang: fr
title: "Ouvrir les sites bloqués en appuyant sur un bouton"
description: "Appuyez sur Se connecter. L’application cherche gratuitement une solution, sans compte."
entrance: open
order: 1
---

# Ouvrir les sites bloqués en appuyant sur un bouton

[English](connect.md)

C’est un VPN gratuit pour votre ordinateur. Appuyez sur un bouton et l’application cherche une solution. Vous n’avez besoin ni de compte ni de réglages.

**Le bouton qu’il vous faut : Se connecter**

## Que faire

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la en toute sécurité](../program/download-warnings.md#if-your-system-warns-about-a-download). Un gros bouton rond s’affiche.
2. Appuyez sur **Se connecter**. La première fois, l’application vous demande si elle peut essayer des serveurs gratuits.
3. Appuyez sur **Compris, se connecter**. Vous préférez ne pas les utiliser ? Choisissez **Seulement sans serveurs d’inconnus**. L’application aura alors moins de solutions à essayer.
4. Attendez, généralement moins d’une minute. Vous voyez **Recherche d’un serveur** et les étapes de la recherche. La première fois, l’application télécharge aussi un composant qui lui manque, environ 20 Mo.
5. Quand le message **Vous êtes connecté** ou **Activé, sans serveur** apparaît, ouvrez le site qui ne s’ouvrait pas.
6. Quand vous avez fini, appuyez sur **Se déconnecter**.

![L’application est connectée : le gros bouton rond, le pays et la vitesse](../assets/screenshots/open/connected.webp)

**À savoir.** Les serveurs gratuits appartiennent à des inconnus. Leur propriétaire peut voir les sites que vous ouvrez. Vous pouvez y regarder des sites et des vidéos, mais évitez d’y saisir des mots de passe ou d’ouvrir votre banque. Quand l’application utilise un proxy gratuit ou une solution sans serveur, votre fournisseur internet voit toujours les sites que vous ouvrez.

## Si ça n’a pas marché

- **« Pas encore ».** Internet fonctionne, mais ce réseau bloque toutes les solutions trouvées. Appuyez sur **Réessayer**.
- **Ça n’a rien changé.** Connectez-vous à un autre Wi-Fi ou au partage de connexion d’un téléphone, puis appuyez sur **Réessayer**.
- **« Ce réseau demande d’abord une connexion ou un paiement. »** Ouvrez un site dans le navigateur et faites le nécessaire. L’application utilisera alors ce réseau comme d’habitude.
- **Rien ne marche.** Réessayez plus tard ou depuis un autre réseau : les serveurs gratuits vont et viennent. Si vous avez acheté un proxy, [connectez-vous avec lui](own-proxy.fr.md).
- **Le composant ne se télécharge pas.** Appuyez de nouveau sur le bouton : le téléchargement reprendra là où il s’est arrêté.
- **Un site ne s’ouvre toujours pas.** Appuyez sur **Un site ne s’ouvre pas ?** et [saisissez son adresse](site-does-not-open.fr.md).
- **Un programme ne passe pas par le VPN.** Activez [**Tout l’ordinateur**](whole-computer.fr.md).
- **Le site de votre banque ne fonctionne pas.** Appuyez sur **Se déconnecter** le temps de l’utiliser, ou [faites passer la banque en dehors du VPN](whole-computer.fr.md#seulement-certains-sites).
- **Internet a disparu après un plantage.** Relancez l’application. [En savoir plus](it-does-not-work.fr.md#internet-ne-marche-plus-du-tout).

## Ce que vous pouvez aussi faire

- **Choisir un pays.** Appuyez sur **Pays**. Au départ, le choix est **Le plus rapide**. Une fois connecté, appuyez sur la carte avec le nom du pays.
- **Laisser l’application faire si un serveur tombe.** Elle passe toute seule au suivant. Si vous avez autorisé les serveurs gratuits, elle peut en choisir un qui appartient à quelqu’un d’autre, même si vous aviez commencé avec votre propre proxy.
- **Fermer la page.** La connexion reste active. Pour vous déconnecter, rouvrez Proxy Workbench. Sur Mac, le menu près de l’horloge permet aussi de le faire.
- **Redémarrer l’ordinateur.** Cochez **Se connecter au démarrage de l’ordinateur** dans **Toutes les méthodes et réglages → Choisir les sites passant par la connexion** : l’application démarre et se connecte de nouveau. Avec **Tout l’ordinateur** activé, appuyez vous-même sur **Se connecter** : le système demande une autorisation à chaque fois.
- **Indiquer les sites qui doivent s’ouvrir.** Appuyez sur **Toutes les méthodes et réglages**, puis sur **Indiquer les sites qui doivent s’ouvrir** et **Quels sites doivent s’ouvrir ?** Saisissez-en jusqu’à huit et appuyez sur **Enregistrer**. L’application ne se connecte qu’avec une solution qui les ouvre tous.
- **Toujours cacher votre adresse.** Certaines solutions ouvrent un site sans serveur, qui voit alors votre adresse. Appuyez sur **Toutes les méthodes et réglages**, puis sur **Choisir les sites passant par la connexion**, cochez **Toujours masquer mon adresse** et appuyez sur **Enregistrer**. L’application ignorera ces solutions. Les appels dans le navigateur et certains programmes peuvent tout de même contourner le VPN : activez aussi [**Tout l’ordinateur**](whole-computer.fr.md).

## Pour les utilisateurs avertis

- **Tor.** Installez Tor Browser depuis [torproject.org](https://www.torproject.org/). Appuyez sur **Toutes les méthodes et réglages**, puis sur **Pour les utilisateurs avertis** et **Tor**. Appuyez sur **Activer**, revenez à la première page et appuyez sur **Se connecter**. Tor est lent. Votre fournisseur peut savoir que vous l’utilisez, mais pas quels sites vous ouvrez.
- **Cloudflare WARP.** Appuyez sur **Toutes les méthodes et réglages**, puis sur **Pour les utilisateurs avertis** et **Cloudflare WARP**. Cochez **J’accepte les conditions de Cloudflare**, puis appuyez sur **Obtenir une clé**.
- **Plus.** [Connecter votre propre serveur](i-have-a-key.fr.md) ou [partager votre internet](help-relatives.fr.md).

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
