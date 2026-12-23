---
layout: guide
lang: fr
title: "Ça ne marche pas : que faire ?"
description: "Retrouvez le message affiché par l’application et voyez sur quoi appuyer."
entrance: both
order: 30
---

# Ça ne marche pas : que faire ?

[English](it-does-not-work.md)

Choisissez **Internet** à gauche et regardez la grande ligne. Elle indique ce qui se passe. **Internet** n’apparaît pas à gauche ? Téléchargez la version 4.0.0 ou plus récente depuis la [page de téléchargement](https://davidvoitenko.github.io/proxy-workbench/download.fr.html).

**Le bouton qu’il vous faut : Réessayer**

## Ce que dit la ligne

| Vous voyez | Que faire |
| --- | --- |
| **Non connecté** | Appuyez sur le gros bouton rond. |
| **Recherche d’un serveur** depuis plus de trois minutes | Appuyez sur le bouton pour arrêter, puis appuyez de nouveau dessus. |
| **Vous êtes connecté** ou **Activé, sans serveur**, mais un site reste inaccessible | Rechargez la page. Toujours inaccessible ? Appuyez sur **Toutes les méthodes et réglages**, puis sur **Savoir pourquoi un site ne s’ouvre pas**, et [saisissez son adresse](site-does-not-open.fr.md). |
| **Connexion faible** | Attendez une minute. L’application choisit un autre serveur. |
| **Pas encore** | Appuyez sur **Réessayer**, puis essayez un autre Wi-Fi ou le partage de connexion d’un téléphone. |
| **Pas d’internet** | Vérifiez le Wi-Fi ou le câble. L’application ne peut pas aider sans connexion internet. |

## Votre proxy ne répond pas

1. Appuyez sur **Toutes les méthodes et réglages**, puis sur **Pour les utilisateurs avertis** et **Mes serveurs**.
2. Appuyez sur **Tout vérifier**. Un proxy ou un serveur qui fonctionne affiche un nombre, par exemple **84 ms**.
3. Tous indiquent **Ne fonctionne pas** ? Demandez un autre proxy au vendeur, ou supprimez-les et appuyez sur **Se connecter** : l’application cherchera des serveurs gratuits.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: La liste des serveurs après vérification, avec les temps de réponse et la mention Ne fonctionne pas -->

## Internet ne marche plus du tout

Prenez une photo de cette partie maintenant : sans internet, vous ne pourrez plus la consulter.

1. Lancez Proxy Workbench et choisissez **Internet**. L’application indique que les réglages réseau de l’ordinateur ne sont pas rétablis ? Appuyez sur **Détails**, puis **Rétablir les réglages**. Si le gros bouton indique **Se déconnecter**, appuyez dessus.
2. L’application ne démarre pas ? Désactivez le proxy à la main.
   - **Windows :** ouvrez **Réglages → Réseau et Internet → Proxy**. Sous **Configuration manuelle du proxy**, désactivez **Utiliser un serveur proxy**. Sous Windows 11, appuyez d’abord sur le bouton voisin et terminez par **Enregistrer**.
   - **Mac :** ouvrez **Réglages Système → Réseau**, choisissez votre connexion, puis **Détails → Proxys**. Désactivez **Proxy web (HTTP)** et **Proxy web sécurisé (HTTPS)**, puis appuyez sur **OK**.

## Demander de l’aide

1. Activez le **Mode avancé**, ouvrez **Fonctionnement** et appuyez sur **Signaler un problème**.
2. Décrivez ce que vous avez fait et appuyez sur **Copier le rapport**.
3. Publiez-le dans les [discussions du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions). Vous pouvez écrire dans la langue de votre choix. Un compte GitHub gratuit est nécessaire ; le site est en anglais.

Tout le monde peut lire votre message. N’y publiez jamais vos liens, mots de passe ni adresses de serveur.

## Si ça n’a pas marché

- **Le système ne vous laisse pas ouvrir l’application.** Consultez [comment l’ouvrir en toute sécurité](../program/download-warnings.md#if-your-system-warns-about-a-download).
- **Il y a trop peu de proxys.** Consultez [Trouver des proxys gratuits qui fonctionnent](find-free-proxies.fr.md).
- **L’application du téléphone ne fonctionne pas.** Consultez le guide [Android](phone-android.fr.md#si-ça-na-pas-marché) ou [iPhone](phone-iphone.fr.md#si-ça-na-pas-marché).

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
