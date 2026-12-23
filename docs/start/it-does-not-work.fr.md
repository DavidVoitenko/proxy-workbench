---
layout: guide
lang: fr
title: "Ça ne marche pas : que faire ?"
description: "Retrouvez le message que l’application vous affiche et voyez sur quoi cliquer."
entrance: both
order: 16
---

# Ça ne marche pas : que faire ?

[English](it-does-not-work.md)

Commencez par la grande ligne en haut de la page **Internet ouvert**. Elle dit ce qui se passe. Vous ne voyez pas **Internet ouvert** à gauche ? Cette partie n’existe que dans les versions plus récentes que la 3.3.3. Le numéro de la vôtre est écrit en bas de la page de l’application.

**Le bouton qu’il vous faut : Tout vérifier**

## Ce que dit la ligne

| Vous voyez | Que faire |
| --- | --- |
| **Non connecté** | Cliquez sur le gros bouton vert. |
| **Connexion…** pendant plusieurs minutes | Cliquez sur le gros bouton pour arrêter. Passez ensuite aux étapes ci-dessous. |
| **Connecté. Vous pouvez ouvrir des sites** | Rechargez la page du site. Il ne s’ouvre toujours pas ? Passez à l’étape 3. |
| **Connexion perdue. Nouvelle tentative…** | Attendez une minute. L’application choisit une autre clé. |
| **Internet est en pause** | Les clés ne répondent pas et la case **Rester hors ligne si la connexion est perdue** est cochée. Cliquez sur **Se déconnecter** pour retrouver internet. Il fonctionne alors sans clé : votre fournisseur d’accès voit de nouveau quels sites vous ouvrez. |
| **Impossible de lire l’état** | Redémarrez l’application : trouvez son icône près de l’horloge (sur un Mac, en haut de l’écran), choisissez Quitter (**Quit**) et ouvrez de nouveau l’application. |

## Que faire

1. Cliquez sur **Clés et réglages**, puis sur **Mes clés** et sur **Tout vérifier**. Une clé qui fonctionne affiche un nombre, par exemple **84 ms**.
2. Elles affichent toutes **Ne fonctionne pas** ? Demandez une nouvelle clé ou choisissez [une solution sans clé](no-key.fr.md).
3. Cliquez sur **Pourquoi ce site ne s’ouvre-t-il pas ?**, tapez l’adresse et cliquez sur **Chercher la cause**. Vous voyez la raison et un bouton qui peut aider.

<!-- screenshot: ../assets/screenshots/open/keys-checked.fr.png | alt: La liste des clés après une vérification, avec les temps de réponse et la mention Ne fonctionne pas -->

## Internet ne marche plus du tout

Prenez cette partie en photo dès maintenant : sans internet, vous ne pourrez plus la lire.

1. Ouvrez Proxy Workbench. Si vous voyez **Rétablir les réglages**, cliquez dessus. Sinon, cliquez sur **Se déconnecter**.
2. L’application ne démarre pas ? Désactivez le proxy à la main.
   - **Windows :** ouvrez **Paramètres → Réseau et Internet → Proxy**. Sous **Configuration manuelle du proxy**, désactivez **Utiliser un serveur proxy**. Sous Windows 11, cliquez d’abord sur le bouton à côté et terminez par **Enregistrer**.
   - **Mac :** ouvrez **Réglages Système → Réseau**, choisissez votre connexion, puis **Détails → Proxys**. Désactivez **Proxy web (HTTP)** et **Proxy web sécurisé (HTTPS)**, puis cliquez sur **OK**.

## Si ça n’a pas marché

- **Le système ne vous laisse pas ouvrir l’application.** Lisez [comment l’ouvrir en toute sécurité](../download-warnings.md#if-your-system-warns-about-a-download) (en anglais).
- **Il y a trop peu de proxys.** Lisez [Trouver des proxys gratuits qui fonctionnent](find-free-proxies.fr.md).
- **Vous voulez demander de l’aide.** Activez **Mode avancé**, ouvrez **Fonctionnement** et cliquez sur **Signaler un problème**. Décrivez ce que vous avez fait, cliquez sur **Copier le rapport** et collez-le dans les [discussions du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions). Il vous faut un compte GitHub gratuit, et ce site est en anglais. Vous pouvez écrire en anglais ou en russe. Tout le monde peut lire ces messages : n’y mettez jamais vos clés, vos mots de passe ni les adresses de vos serveurs.

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
