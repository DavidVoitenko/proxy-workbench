---
layout: guide
lang: fr
title: "Ça ne marche pas : que faire ?"
description: "Retrouvez le message affiché par l’application et voyez sur quoi appuyer."
entrance: both
order: 1
---

# Ça ne marche pas : que faire ?

[English](it-does-not-work.md)

**iPhone / iPad**. Vérifiez le profil sélectionné et le bouton du VPN dans sing-box. Si le raccourci échoue, activez le VPN dans sing-box. Actualisez la liste des serveurs, choisissez un autre pays et relancez la vérification. [Comment utiliser les options](iphone-auto-switch.fr.md) · [Sans application ni App Store](iphone-built-in-vpn.fr.md)

Sur ordinateur, choisissez **Internet** à gauche et regardez la grande ligne : elle indique ce qui se passe. Sur un téléphone Android, commencez par [Tout va bien ?](#health). **Internet** n’apparaît pas à gauche ? Téléchargez la version 4.0.0 ou plus récente depuis la [page de téléchargement](https://proxyworkbench.com/download.fr.html).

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

1. Sur un ordinateur, appuyez sur **Ça ne marche pas ? Écrivez-nous** sur la carte d’erreur, dans la vérification de connexion ou dans **Fonctionnement**. Sur un téléphone Android, touchez **Ça ne marche pas ? Écrivez-nous** sur la carte **Échec de la connexion** ou dans **Plus**.
2. Écrivez ce que vous vouliez ouvrir et ce qui s’est passé. N’indiquez ni mots de passe, ni clés, ni adresses privées. Relisez le texte prêt sous votre message.
3. Choisissez **Copier et ouvrir Telegram** (aucun compte GitHub n’est nécessaire) ou **Copier et ouvrir GitHub**, puis collez le texte dans la discussion ou dans une nouvelle discussion. Si les deux sont bloqués pour le moment, choisissez **Juste copier** et envoyez-le plus tard. L’application n’envoie rien d’elle-même.

## Si ça n’a pas marché

- **Le système ne vous laisse pas ouvrir l’application.** Consultez [comment l’ouvrir en toute sécurité](../program/download-warnings.md#if-your-system-warns-about-a-download).
- **Connecté, mais rien ne s’ouvre.** [Cinq raisons dans l’ordre](connected-but-nothing-opens.fr.md).
- **Un autre VPN gêne.** [Désactivez-le ou supprimez-le](turn-off-vpn.fr.md).
- **On vous a facturé un VPN ?** [Comment annuler](cancel-vpn-subscription.fr.md).
- **Il y a trop peu de proxys.** Consultez [Trouver des proxys gratuits qui fonctionnent](find-free-proxies.fr.md).
- **L’application du téléphone ne fonctionne pas.** Consultez le guide [Android](phone-android.fr.md#si-ça-na-pas-marché) ou [iPhone](phone-iphone.fr.md#si-ça-na-pas-marché).

Cela n’a pas marché ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
