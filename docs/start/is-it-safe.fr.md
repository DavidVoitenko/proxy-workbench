---
layout: guide
lang: fr
title: "Est-ce sûr ?"
description: "Qui voit les sites que vous ouvrez, ce qu’on peut faire ou non via le serveur d’un inconnu et comment réagir si vous avez déjà saisi un mot de passe."
entrance: open
order: 4
---

# Est-ce sûr ?

[English](is-it-safe.md)

Le serveur d’un inconnu convient pour consulter des sites et regarder des vidéos. Ne l’utilisez pas pour vos mots de passe, votre banque, votre travail ou vos documents.

Des inconnus gèrent les serveurs et proxys gratuits. Nous ne les connaissons pas et ne pouvons pas nous en porter garants. L’application récupère leurs adresses dans des listes publiques sur Internet. Personne ne sait pourquoi quelqu’un a ouvert son serveur à tous : un proxy peut même être ouvert par erreur.

## Qui voit quoi

<!-- who-sees -->

| Méthode | Qui voit les sites que vous ouvrez | Adapté à | À éviter pour |
| --- | --- | --- | --- |
| **Serveur gratuit** | Son propriétaire, un inconnu. Il voit aussi votre adresse. | Les sites et vidéos sans vous connecter à un compte | Les mots de passe, votre banque, le travail, les documents, les torrents |
| **Proxy gratuit** | Son propriétaire, un inconnu, qui voit aussi votre adresse. Votre fournisseur d’accès également : la connexion à un proxy n’est généralement pas chiffrée. | Les pages publiques et voir comment un site s’affiche depuis un autre pays | Les mots de passe, votre banque, le travail, les documents, les torrents |
| **Proxy ou VPN payant** | Le vendeur, qui voit aussi votre adresse et sait généralement qui a payé. Avec un proxy non chiffré, votre fournisseur d’accès aussi. | Tout ce que vous êtes prêt à confier au vendeur | Votre banque et vos documents, sauf si vous êtes sûr de pouvoir lui faire confiance |
| [**Votre propre serveur**](own-server.fr.md) | L’hébergeur voit où va le trafic du serveur et sait généralement qui paie. Aucun inconnu ne l’utilise. | Les comptes, les e-mails et les usages quotidiens. Une banque peut refuser l’adresse d’un serveur. | Le partager avec des inconnus : tout ce qu’ils font semblera venir de vous |
| **Sans serveur** | Votre fournisseur d’accès, comme d’habitude. | Tout ce que vous faites sur Internet comme d’habitude, y compris utiliser votre banque | Masquer votre adresse : les sites la voient |

Une clé publiée pour tout le monde dans une discussion ou un canal donne aussi accès à un serveur gratuit : il est géré par un inconnu. L’application ne peut pas distinguer cette clé de la vôtre et la traite comme telle.

Une clé WARP gratuite, c’est différent : Cloudflare, une entreprise, remplace le propriétaire du serveur et voit aussi votre adresse.

Pourquoi éviter les torrents ? Toutes les personnes qui partagent le même fichier voient l’adresse du serveur, et son propriétaire reçoit les plaintes. Un logiciel de torrent peut aussi contourner la connexion et révéler votre adresse.

## Ce qui vous protège

- **Chiffrement des sites : `https://`.** Le propriétaire du serveur voit le nom du site, mais pas ce que vous lisez ni ce que vous saisissez. Une page signalée comme « Non sécurisée » par le navigateur peut être lue et modifiée. Si le navigateur vous avertit au sujet du certificat, fermez la page.
- **Vérification des certificats.** Avant de se connecter, l’application ouvre un vrai site via le serveur et vérifie son certificat. Elle n’utilise pas un serveur qui le falsifie.
- **Pages non chiffrées.** L’application ne laisse pas passer les pages ordinaires en `http://` via les serveurs et proxys gratuits qu’elle trouve : leur propriétaire pourrait les lire et les modifier. Sur téléphone, vous pouvez les autoriser jusqu’à votre déconnexion : **Plus → Pour les utilisateurs avertis → Ce qui est protégé actuellement**. Elles s’ouvrent avec une clé que vous ajoutez vous-même.
- **Deux serveurs.** La connexion peut passer par deux serveurs successifs. Le premier voit votre adresse, mais pas les sites ; le second voit les sites, mais pas votre adresse. C’est plus lent. Cela n’aide pas si les deux serveurs appartiennent à la même personne ou si le second est un proxy non chiffré. Il y a aussi **Cloisonnée**, sur ordinateur dans **Toutes les méthodes et réglages → Protection : normale, cloisonnée ou double**, et sur Android dans **Plus → Protection** : un serveur avec Cloudflare WARP derrière lui, de sorte que le propriétaire du serveur ne voit pas les sites que vous consultez et que Cloudflare ne voit pas votre adresse. [En savoir plus](../vpn/double-protection.md)

## Ce que l’application ne peut pas faire

- Savoir qui gère un serveur gratuit ni ce qu’il enregistre. Une vérification confirme que le serveur fonctionne, pas qu’il est fiable.
- Vérifier tous les sites. Un serveur peut falsifier un site qui n’a pas été vérifié ; dans ce cas, seul le navigateur vous avertit.
- Surveiller un proxy que vous avez copié dans une autre application. Ces vérifications n’y fonctionnent pas.
- Vous cacher d’un site auquel vous êtes connecté.
- Vous protéger contre un virus dans un fichier ou un faux site.
- Cacher à votre fournisseur d’accès que vous utilisez un VPN.

## Si vous avez déjà saisi quelque chose via le serveur d’un inconnu

1. Déconnectez-vous. Faites la suite avec votre connexion Internet habituelle. Si le site ne s’ouvre pas ainsi, utilisez votre propre serveur ou un VPN de confiance.
2. Changez le mot de passe de ce site et de tous ceux où vous utilisez le même.
3. Activez la validation en deux étapes : un mot de passe et un code.
4. Dans les paramètres du compte, déconnectez tous les autres appareils.
5. Vous avez saisi une carte bancaire ? Appelez votre banque au numéro indiqué sur la carte.

Si l’adresse du site était correcte et que le navigateur n’a ni signalé la page comme « Non sécurisée » ni affiché d’avertissement, il est probable que personne n’ait vu le mot de passe. Il reste préférable de le changer.

## Ce qui dépend de vous

- **La loi.** Les lois sur les VPN et les proxys varient selon les pays. Renseignez-vous sur celles qui s’appliquent : vous êtes responsable de votre utilisation de l’application ([Un VPN est-il légal là où vous vivez ?](is-vpn-legal.fr.md)).
- **Au travail.** L’usage commercial et interne est autorisé selon nos licences ; demandez d’abord à votre administrateur informatique ([Puis-je l’utiliser au travail ?](use-at-work.fr.md)).
- **Sans compte ni publicité.** L’application fonctionne sans inscription, sans publicité et sans pièce d’identité ([Un VPN sans inscription, publicité ni pièce d’identité](no-account-no-ads.fr.md)).
- **Les serveurs d’autres personnes.** N’y faites pas d’attaques, n’envoyez pas de spam, ne tentez pas de vous introduire dans des systèmes et n’effectuez pas de téléchargements massifs. D’autres personnes les utilisent aussi.
- **Aucune garantie.** L’application est gratuite et fournie sans garantie, comme indiqué dans ses licences : [pour ordinateur](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) et [pour Android](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE). Cette page ne constitue pas un conseil juridique. [Conditions d’utilisation](../terms.md)

## Où trouver cette page dans l’application

- **Sur ordinateur :** **Internet → Toutes les méthodes et réglages → Est-ce sûr ?** Le même lien se trouve dans la question avant les serveurs gratuits et sous la liste des proxys.
- **Sur un téléphone Android :** **Plus → Aide → Est-ce sûr ?**

## Si avoir un VPN sur votre téléphone vous met en danger

Sur Android, ouvrez **Plus → Une application qui passe inaperçue** :

- **Icône et nom sur l’écran d’accueil.** Choisissez Calculatrice, Notes, Météo ou Horloge pour l’écran d’accueil et Android TV. Les notifications deviennent neutres et restent masquées sur l’écran de verrouillage. Le bouton des réglages rapides et le widget de l’écran d’accueil restent neutres eux aussi, ou vous pouvez les retirer. Android affiche toujours le vrai nom dans ses réglages, l’icône VPN dans la barre d’état lorsque la connexion est active et la notification exigée par le système.
- **Verrouillage de l’application.** Exigez le déverrouillage du téléphone (empreinte, visage, code PIN ou schéma) à l’ouverture de l’application, tout de suite ou après 1 ou 5 minutes en arrière-plan. Les pages de l’application n’apparaissent jamais dans la liste des applications récentes. La connexion, le bouton des réglages rapides et les boutons de notification restent actifs afin que vous puissiez toujours couper la connexion.
- **Tout effacer.** Après une confirmation, ce bouton supprime du téléphone toutes les connexions, tous les réglages, listes et journaux enregistrés, puis ferme l’application comme juste après son installation.

Vous ne savez pas ce qu’il vous faut ? [Proxy, VPN, Tor ou DNS](vpn-proxy-tor-dns.fr.md). Vous voulez vous débarrasser d’un VPN ? [Désactivez-le ou supprimez-le](turn-off-vpn.fr.md) et [annulez l’abonnement](cancel-vpn-subscription.fr.md).

Vous préférez éviter complètement les inconnus ? Prenez [un proxy ou un VPN auprès d’une personne de confiance](i-have-a-key.fr.md) ou configurez [votre propre serveur](own-server.fr.md). Les adresses que l’application contacte d’elle-même sont indiquées dans [Confidentialité](../privacy.md).

Un problème ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
