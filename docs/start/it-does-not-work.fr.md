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

Sur ordinateur, choisissez **Internet** à gauche et regardez la grande ligne : elle indique ce qui se passe. Sur un téléphone Android, commencez par [Tout va bien ?](#health). **Internet** n’apparaît pas à gauche ? Téléchargez la version 4.0.0 ou plus récente depuis la [page de téléchargement](https://davidvoitenko.github.io/proxy-workbench/download.fr.html).

**Le bouton qu’il vous faut : Réessayer**

## Ce que dit la ligne

| Vous voyez | Que faire |
| --- | --- |
| **Non connecté** | Appuyez sur le gros bouton rond. |
| **Recherche d’un serveur** depuis plus de trois minutes | Appuyez sur le bouton pour arrêter, puis appuyez de nouveau dessus. |
| **Vous êtes connecté** ou **Activé, sans serveur**, mais un site reste inaccessible | Rechargez la page. Toujours inaccessible ? Appuyez sur **Toutes les méthodes et réglages**, puis sur **Savoir pourquoi un site ne s’ouvre pas**, et [saisissez son adresse](site-does-not-open.fr.md). |
| **Connexion faible** | Attendez une minute. L’application choisit un autre serveur. |
| **Pas encore** | Appuyez sur **Réessayer**, puis essayez un autre Wi-Fi ou le partage de connexion d’un téléphone. |
| **Pas d’Internet** | Vérifiez le Wi-Fi ou le câble. L’application ne peut pas aider sans connexion Internet. |

## Votre proxy ne répond pas

1. Appuyez sur **Toutes les méthodes et réglages**, puis sur **Pour les utilisateurs avertis** et **Mes serveurs**.
2. Appuyez sur **Tout vérifier**. Un proxy ou un serveur qui fonctionne affiche un nombre, par exemple **84 ms**.
3. Tous indiquent **Ne fonctionne pas** ? Demandez un autre proxy au vendeur. Ou supprimez-les, revenez à **Internet** et appuyez sur **Se connecter** : l’application cherchera des serveurs gratuits.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: La liste des serveurs après vérification, avec les temps de réponse et la mention Ne fonctionne pas -->

## Internet ne marche plus du tout

Prenez une photo de cette partie maintenant : sans Internet, vous ne pourrez plus la consulter.

1. Lancez Proxy Workbench et choisissez **Internet**. L’application indique que les réglages réseau de l’ordinateur ne sont pas rétablis ? Appuyez sur **Détails**, puis sur **Rétablir les réglages**. Si le gros bouton indique **Se déconnecter**, appuyez dessus.
2. L’application ne démarre pas ? Désactivez le proxy à la main.
   - **Windows :** ouvrez **Paramètres → Réseau et Internet → Proxy** et trouvez **Configuration manuelle du proxy**. Sous Windows 11, appuyez sur le bouton à côté de **Utiliser un serveur proxy**, désactivez l’interrupteur et appuyez sur **Enregistrer**. Sous Windows 10, désactivez **Utiliser un serveur proxy**.
   - **Mac :** ouvrez **Réglages Système → Réseau**, choisissez votre connexion, puis **Détails → Proxys**. Désactivez **Proxy web (HTTP)** et **Proxy web sécurisé (HTTPS)**, puis appuyez sur **OK**.

<a id="health"></a>
## Tout va bien ?

Dans l’application Android, ouvrez **Plus**, puis **Aide**, et touchez la première ligne **Tout va bien ?**. Cette même ligne apparaît aussi après l’échec d’une connexion sous **Autres**.

1. Touchez **Vérifier**.
2. Attendez quelques secondes. L’application vérifie Internet, les réglages du téléphone, les listes de serveurs et le VPN, puis indique quoi réparer en premier.
3. Chaque ligne affiche un état et, lorsque l’application peut aider, un bouton. En bas, une courte phrase indique quoi faire en premier.
4. Si vous souhaitez écrire au projet, touchez **Copier le rapport**. Le texte ne contient aucune adresse, aucun nom de réseau, de site ou d’application.

Lorsque vous masquez votre adresse ou utilisez la protection double, la vérification directe du réseau est ignorée, sauf si vous l’autorisez.

## Demander de l’aide

1. Sur un ordinateur, activez **Avancé**, ouvrez **Fonctionnement** et appuyez sur **Signaler un problème**. Sur un téléphone Android, copiez le rapport comme décrit plus haut et passez à l’étape 3.
2. Décrivez ce que vous avez fait et appuyez sur **Copier le rapport**. Tout le monde peut lire ce que vous publiez, alors n’y mettez pas vos liens, mots de passe ni adresses de serveur.
3. Publiez-le dans les [discussions du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions). Vous pouvez écrire dans la langue de votre choix. Un compte GitHub gratuit est nécessaire ; le site est en anglais.

## Si ça n’a pas marché

- **Le système ne vous laisse pas ouvrir l’application.** Consultez [comment l’ouvrir en toute sécurité](../program/download-warnings.md#if-your-system-warns-about-a-download).
- **Il y a trop peu de proxys.** Consultez [Trouver des proxys gratuits qui fonctionnent](find-free-proxies.fr.md).
- **L’application du téléphone ne fonctionne pas.** Consultez le guide [Android](phone-android.fr.md#si-ça-na-pas-marché) ou [iPhone](phone-iphone.fr.md#si-ça-na-pas-marché).

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
