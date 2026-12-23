---
layout: guide
lang: fr
title: "Est-ce sûr ?"
description: "Qui voit les sites que vous ouvrez, ce qu’on peut faire sur le serveur d’un inconnu et comment réagir si vous avez déjà saisi un mot de passe."
entrance: both
order: 15.5
---

# Est-ce sûr ?

[English](is-it-safe.md)

Le serveur d’un inconnu convient pour les sites et les vidéos. N’y utilisez pas de mots de passe, n’accédez pas à votre banque et ne l’utilisez pas pour le travail ou des documents.

Les serveurs et proxys gratuits sont gérés par des inconnus. Nous ne les connaissons pas et ne pouvons pas nous porter garants. L’application récupère leurs adresses dans des listes publiques sur internet. Personne ne sait pourquoi quelqu’un a ouvert son serveur à tous : un proxy peut même être ouvert par erreur.

## Qui voit quoi

| Méthode | Qui voit les sites que vous ouvrez | Adapté à | À éviter pour |
| --- | --- | --- | --- |
| **Serveur gratuit** | Son propriétaire, un inconnu. Il voit aussi votre adresse. | Les sites et vidéos sans connexion à un compte | Mots de passe, banque, travail, documents, torrents |
| **Free proxy** | Son propriétaire, un inconnu, qui voit aussi votre adresse. Votre fournisseur d’accès également : la liaison avec un proxy n’est généralement pas chiffrée. | Les pages publiques et l’affichage d’un site depuis un autre pays | Mots de passe, banque, travail, documents, torrents |
| **Paid proxy or VPN** | Le vendeur, qui voit aussi votre adresse et sait généralement qui a payé. Avec un proxy non chiffré, votre fournisseur d’accès aussi. | Tout ce que vous confieriez au vendeur | Banque et documents, sauf si vous êtes sûr de pouvoir lui faire confiance |
| [**Votre serveur**](own-server.fr.md) | L’hébergeur voit où va le trafic du serveur et sait généralement qui paie. Aucun inconnu ne l’utilise. | Comptes, courrier et usage quotidien. Une banque peut refuser l’adresse d’un serveur. | Le partager avec des inconnus : leurs actions sembleront venir de vous |
| **Sans serveur** | Votre fournisseur d’accès, comme d’habitude. | Tout ce que vous faites sur internet, y compris les opérations bancaires | Masquer votre adresse : les sites la voient |

Une clé publiée pour tous dans une conversation ou une chaîne est aussi un serveur gratuit : elle appartient à un inconnu. L’application ne peut pas distinguer cette clé de la vôtre et la traite comme telle.

Une clé WARP gratuite, c’est différent : Cloudflare, une entreprise, remplace le propriétaire du serveur et voit aussi votre adresse.

Pourquoi éviter les torrents ? Toutes les personnes qui partagent le même fichier voient l’adresse du serveur, et son propriétaire reçoit les plaintes. Un logiciel de torrent peut aussi contourner la connexion et révéler votre adresse.

## Ce qui vous protège

- **Chiffrement des sites : `https://`.** Le propriétaire du serveur voit le nom du site, mais pas ce que vous lisez ni ce que vous saisissez. Une page signalée comme « Non sécurisé » par le navigateur peut être lue et modifiée. Si le navigateur signale un problème de certificat, fermez la page.
- **Vérification des certificats.** Avant la connexion, l’application ouvre un site fiable par le serveur et vérifie son certificat. Elle n’utilise pas un serveur qui le remplace.
- **Pages non chiffrées.** L’application bloque les pages ordinaires en `http://` par les serveurs et proxys gratuits qu’elle trouve : leur propriétaire pourrait les lire et les modifier. Sur téléphone, vous pouvez les autoriser jusqu’à votre déconnexion : **Plus → Pour les utilisateurs avertis → Ce qui est protégé actuellement**. Elles s’ouvrent avec une clé que vous ajoutez vous-même.
- **Deux serveurs.** La connexion peut passer par deux serveurs successifs. Le premier voit votre adresse, mais pas les sites ; le second voit les sites, mais pas votre adresse. C’est plus lent. Cela n’aide pas si les deux serveurs appartiennent à la même personne ou si le second est un proxy non chiffré.

## Ce que l’application ne peut pas faire

- Savoir qui gère un serveur gratuit ni ce qu’il enregistre. La vérification confirme que le serveur fonctionne, pas qu’il est fiable.
- Vérifier tous les sites. Un serveur peut falsifier un site qui n’a pas été vérifié ; seul le navigateur vous avertira alors.
- Surveiller un proxy que vous avez copié dans un autre programme. Ces vérifications n’y fonctionnent pas.
- Vous cacher d’un site sur lequel vous vous êtes connecté.
- Vous protéger contre un virus dans un fichier ou un faux site.
- Cacher à votre fournisseur d’accès que vous utilisez un VPN.

## Si vous avez déjà saisi quelque chose via le serveur d’un inconnu

1. Déconnectez-vous. Faites la suite avec votre connexion habituelle. Si le site ne s’ouvre pas ainsi, utilisez votre propre serveur ou un VPN de confiance.
2. Changez le mot de passe sur ce site et partout où vous utilisez le même.
3. Activez la validation en deux étapes : un mot de passe et un code.
4. Dans les réglages du compte, déconnectez tous les autres appareils.
5. Vous avez utilisé une carte ? Appelez votre banque au numéro imprimé dessus.

Si l’adresse du site était correcte et que le navigateur ne l’a pas signalé comme « Non sécurisé » et n’a affiché aucun avertissement, il est peu probable que quelqu’un ait vu votre mot de passe. Cela vaut tout de même la peine de le changer.

## Ce qui dépend de vous

- **La loi.** Les lois sur les VPN et les proxys varient selon les pays. Renseignez-vous sur celles qui s’appliquent : vous êtes responsable de l’utilisation de l’application.
- **Les serveurs d’autres personnes.** N’y faites pas d’attaques, n’envoyez pas de spam, ne tentez pas de vous introduire dans des systèmes et n’effectuez pas de téléchargements massifs. D’autres personnes les utilisent aussi.
- **Aucune garantie.** L’application est gratuite et fournie sans garantie, comme indiqué dans ses licences : [pour ordinateur](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) et [pour Android](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE). Cette page ne constitue pas un conseil juridique.

## Où trouver cette page dans l’application

- **Sur ordinateur :** **Internet → Toutes les méthodes et réglages → How safe is it?** Le même lien se trouve dans la question avant les serveurs gratuits et sous la liste des proxys.
- **Sur un téléphone Android :** **Plus → Aide → How safe is it?**

Vous préférez éviter complètement les inconnus ? Prenez [un proxy ou un VPN auprès d’une personne de confiance](i-have-a-key.fr.md) ou configurez [votre propre serveur](own-server.fr.md). Les adresses auxquelles l’application elle-même fait appel sont indiquées dans [Confidentialité](../privacy.md).

Un problème ? Demandez à une IA ou [écrivez au projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
