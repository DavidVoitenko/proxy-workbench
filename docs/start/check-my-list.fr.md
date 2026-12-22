---
layout: guide
lang: fr
title: "Vérifier ma propre liste de proxys"
description: "Collez votre liste et voyez quels proxys ouvrent le site dont vous avez besoin."
entrance: proxies
order: 21
---

# Vérifier ma propre liste de proxys

[English](check-my-list.md)

Vous avez une liste de proxys et voulez savoir lesquels ouvrent le site dont vous avez besoin.

**Le bouton qu’il vous faut : Trouver et vérifier**

## Que faire

1. Ouvrez Proxy Workbench et choisissez **Sources** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html), puis [ouvrez-la sans risque](../download-warnings.md#if-your-system-warns-about-a-download).
2. Décochez **Charger les proxys depuis les sources**. L’application n’ajoutera alors rien depuis les listes publiques.
3. Sous **Ajouter votre propre liste**, collez vos proxys, un par ligne. Ils ressemblent à `203.0.113.5:8080` ou `socks5://203.0.113.5:1080`. Vous pouvez aussi cliquer sur **↑ Choisir un fichier TXT**.
4. Choisissez **Recherche** à gauche et cliquez sur **Démarrage rapide**, si la rubrique n’est pas déjà ouverte.
5. Dans **De quoi avez-vous besoin ?**, choisissez **Mon site web** et saisissez l’adresse d’un site que vous avez le droit de vérifier.
6. Cliquez sur **Trouver et vérifier**. Le compteur indique le nombre de proxys fonctionnels.
7. Cliquez sur **Copier** pour les récupérer, ou ouvrez **Résultats** pour voir leur vitesse.

![La page Sources : les listes publiques à gauche et votre liste à droite](../assets/screenshots/sources-dark.png)

## Si ça n’a pas marché

- **Vos proxys demandent un identifiant et un mot de passe.** Cette liste ne les accepte pas. Utilisez [Mon propre proxy](own-proxy.fr.md) pour vous connecter par leur intermédiaire, ou [Mes proxys](../personal.md) pour en vérifier plusieurs.
- **L’application s’est arrêtée à 20.** Dans **Arrêter après avoir trouvé**, saisissez le nombre de proxys de votre liste.
- **Aucun proxy n’a été trouvé.** Ouvrez **Résultats** et choisissez **Échoués** pour voir les raisons. Si vos lignes ne précisent pas de protocole, cochez **Essayer HTTP, SOCKS4 et SOCKS5 pour les adresses sans protocole** dans **Sources**.
- **Il y a des adresses qui ne sont pas les vôtres.** L’application garde en mémoire les adresses trouvées auparavant.
- **Tout n’a pas été vérifié à temps.** Cette vérification rapide s’arrête au bout de trois minutes. Pour une longue liste, utilisez le formulaire complet de la page **Recherche**. Le [manuel](../manual.en.md#check) l’explique (en anglais).
