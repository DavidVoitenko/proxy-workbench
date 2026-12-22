---
layout: guide
lang: fr
title: "Un VPN gratuit avec des proxys gratuits"
description: "L’application trouve des proxys gratuits, les vérifie sur vos sites et se connecte avec l’un d’eux."
entrance: open
order: 8
---

# Un VPN gratuit avec des proxys gratuits

[English](free-proxies-vpn.md)

Le bouton **Se connecter** essaie déjà des proxys gratuits si aucune meilleure solution ne fonctionne. Suivez ce guide si vous voulez utiliser ces proxys, par exemple pour un seul site.

**Le bouton qu’il vous faut : Trouver et se connecter**

## Que faire

1. Ouvrez Proxy Workbench et choisissez **Internet ouvert** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la en toute sécurité](../download-warnings.md#if-your-system-warns-about-a-download).
2. Appuyez sur **Toutes les solutions et réglages**, puis sur **Se connecter sans mon propre serveur**.
3. Ouvrez **Proxys gratuits : trouver, vérifier et se connecter**.
4. Saisissez le site voulu, ou laissez le champ vide.
5. Appuyez sur **Trouver et se connecter**. L’application consulte les listes publiques et affiche **Vérification des proxys** avec le nombre de résultats.
6. Quand le message **Connecté. Vous pouvez ouvrir des sites** apparaît, ouvrez le site.

<img src="../assets/screenshots/open/free-proxies.webp" alt="L’application compte les proxys gratuits qu’elle a vérifiés" width="440">

## Ce que l’application vérifie

- Que le site indiqué s’ouvre bien avec le proxy.
- Que personne ne remplace le certificat du site. L’application écarte les proxys qui le font.
- Que le proxy fonctionne encore. S’il tombe, l’application passe au suivant et vous prévient s’il en reste peu.

## Ce que voit le propriétaire du proxy

Ces proxys sont gérés par des inconnus. Leur propriétaire voit votre adresse et les sites que vous ouvrez. Il ne voit pas ce que vous lisez ou écrivez sur un site en `https://`.

**Évitez-les** pour la banque, vos e-mails, le travail et tout ce qui demande un mot de passe. Pour cela, utilisez [votre serveur ou proxy](i-have-a-key.fr.md).

## Si ça n’a pas marché

- **Aucun proxy trouvé.** Laissez le champ du site vide et appuyez de nouveau sur le bouton.
- **C’est lent.** C’est courant avec les proxys gratuits. Appuyez sur **Chercher d’autres proxys gratuits**.
- **Ça a marché, puis ça s’est arrêté.** Les proxys gratuits durent quelques heures, pas des mois. Relancez la recherche.
- **Vous avez besoin des adresses elles-mêmes.** Consultez [Trouver des proxys gratuits qui fonctionnent](find-free-proxies.fr.md).
