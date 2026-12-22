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

1. Ouvrez Proxy Workbench et choisissez **Internet ouvert** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la en toute sécurité](../download-warnings.md#if-your-system-warns-about-a-download). Un gros bouton rond s’affiche.
2. Appuyez sur **Se connecter**. La première fois, l’application vous demande si elle peut essayer des serveurs gratuits.
3. Appuyez sur **D’accord, se connecter**. Vous préférez ne pas les utiliser ? Choisissez **Se connecter sans mon propre serveur**. L’application aura alors moins de solutions à essayer.
4. Attendez, généralement moins d’une minute. Vous voyez **Recherche d’un serveur** et les étapes de la recherche. La première fois, l’application télécharge aussi un composant qui lui manque, environ 20 Mo.
5. Quand le message **Connecté. Vous pouvez ouvrir des sites** apparaît, ouvrez le site qui ne s’ouvrait pas.
6. Quand vous avez fini, appuyez sur **Se déconnecter**.

![L’application est connectée : le gros bouton rond, le pays et la vitesse](../assets/screenshots/open/connected.webp)

**À savoir.** Les serveurs gratuits appartiennent à des inconnus. Leur propriétaire peut voir les sites que vous ouvrez. Vous pouvez y regarder des sites et des vidéos, mais évitez d’y saisir des mots de passe ou d’ouvrir votre banque.

## Si ça n’a pas marché

- **« Pas encore ».** Internet fonctionne, mais ce réseau bloque toutes les solutions trouvées. Appuyez sur **Réessayer**.
- **Ça n’a rien changé.** Connectez-vous à un autre Wi-Fi ou au partage de connexion d’un téléphone, puis appuyez sur **Se connecter**.
- **Rien ne marche.** Appuyez sur **Demander à un proche de partager sa connexion**. Une personne chez qui les sites s’ouvrent peut [partager sa connexion avec vous](help-relatives.fr.md).
- **Le composant ne se télécharge pas.** Appuyez de nouveau sur le bouton : le téléchargement reprendra là où il s’est arrêté.
- **Un site ne s’ouvre toujours pas.** Appuyez sur **Un site ne s’ouvre pas ?** et [saisissez son adresse](site-does-not-open.fr.md).
- **Un programme ne passe pas par le VPN.** Activez [**Tout l’ordinateur**](whole-computer.fr.md).
- **Le site de votre banque ne fonctionne pas.** Appuyez sur **Se déconnecter** le temps de l’utiliser, ou [faites passer la banque en dehors du VPN](whole-computer.fr.md#seulement-certains-sites).
- **Internet a disparu après un plantage.** Relancez l’application. [En savoir plus](it-does-not-work.fr.md#internet-ne-marche-plus-du-tout).

## Ce que vous pouvez aussi faire

- **Choisir un pays.** Appuyez sur **Pays**. Au départ, le choix est **Le plus rapide**.
- **Laisser l’application faire si un serveur tombe.** Elle passe toute seule au suivant.
- **Fermer la page.** La connexion reste active. Le menu près de l’horloge l’indique et permet de se déconnecter.
- **Redémarrer l’ordinateur.** Si vous étiez connecté, l’application se reconnecte au démarrage.
- **Indiquer les sites qui doivent s’ouvrir.** Appuyez sur **Toutes les solutions et réglages**, puis sur **Choisir les sites qui doivent s’ouvrir**. L’application ne se connecte qu’à un serveur qui ouvre tous les sites indiqués, jusqu’à huit.
- **Toujours cacher votre adresse.** Certaines solutions ouvrent un site sans serveur, qui voit alors votre adresse. Cochez **Toujours masquer mon adresse** : l’application ne les essaiera plus.
- **Utiliser Tor.** Installez Tor Browser depuis [torproject.org](https://www.torproject.org/). Dans **Toutes les solutions et réglages**, ouvrez **Tor**, appuyez sur **Activer**, puis sur **Se connecter**. Tor est lent. Votre fournisseur peut savoir que vous l’utilisez, mais pas quels sites vous ouvrez.
- **Utiliser Cloudflare WARP.** Vous le trouverez aussi dans **Toutes les solutions et réglages**. C’est gratuit, mais vous devez accepter les conditions de Cloudflare.
