---
layout: guide
lang: fr
title: "Vérifier ma propre liste de proxys"
description: "Collez votre liste et voyez quels proxys ouvrent le site dont vous avez besoin."
entrance: proxies
order: 13
---

# Vérifier ma propre liste de proxys

[English](check-my-list.md)

Vous avez une liste de proxys et vous voulez savoir lesquels ouvrent le site dont vous avez besoin.

**Le bouton qu’il vous faut : Trouver et vérifier**

## Que faire

1. Ouvrez Proxy Workbench et choisissez **Sources** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la en toute sécurité](../download-warnings.md#if-your-system-warns-about-a-download) (en anglais).
2. Décochez **Charger les proxys des sources**. L’application n’ajoute alors plus rien depuis les listes publiques.
3. Sous **Ajouter votre propre liste**, collez vos proxys, un par ligne. Ils ressemblent à `203.0.113.5:8080` ou à `socks5://203.0.113.5:1080`. Vous pouvez aussi cliquer sur **↑ Choisir un fichier TXT**.
4. Choisissez **Recherche** à gauche et cliquez sur **Démarrage rapide**, si cette partie n’est pas encore ouverte.
5. Dans **Quel usage du proxy ?**, choisissez **Mon site web** et tapez l’adresse d’un site que vous avez le droit de vérifier.
6. Dans **Arrêter après avoir trouvé**, tapez le nombre de proxys de votre liste. Sinon, l’application s’arrête à 20.
7. Cliquez sur **Trouver et vérifier**. La ligne en dessous compte les proxys qui fonctionnent.
8. Cliquez sur **Copier** pour les récupérer, ou sur **Résultats** pour voir la vitesse de chacun.

![La page Sources : les listes publiques à gauche, votre liste à droite](../assets/screenshots/sources-dark.png)

## Si ça n’a pas marché

- **Vos proxys ont un identifiant et un mot de passe.** Cette liste ne les accepte pas. Utilisez plutôt [Mes proxys](../personal.md) (en anglais).
- **Rien n’a été trouvé.** Ouvrez **Résultats** et choisissez **Échoué** pour voir les raisons. Si vos lignes n’indiquent pas de protocole, cochez **Essayer HTTP, SOCKS4 et SOCKS5 pour les adresses sans protocole** dans **Sources**.
- **Vous voyez des adresses qui ne sont pas les vôtres.** L’application garde en mémoire ce qu’elle a récupéré auparavant.
- **Tout n’a pas été vérifié à temps.** Cette vérification rapide s’arrête au bout de trois minutes. Pour une longue liste, utilisez le formulaire complet de la page **Recherche**. Le [guide d’utilisation](../manual.en.md#check) (en anglais) l’explique.

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
