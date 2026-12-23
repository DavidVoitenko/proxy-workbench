# Feuille de route

[English](next.md#en) · [Русский](next.md#ru) · [Українська](next.uk.md) · [Deutsch](next.de.md) · [Español](next.es.md) · [Français](next.fr.md) · [Italiano](next.it.md) · [Polski](next.pl.md) · [Português](next.pt.md) · [Türkçe](next.tr.md) · [日本語](next.ja.md) · [简体中文](next.zh-CN.md)

## Où nous voulons aller

Notre objectif : **un bouton pour ouvrir internet sur tous les appareils de la maison.** L’ordinateur et le téléphone Android sont déjà pris en charge. Voici la suite :

| Projet | Pourquoi | Première étape |
| --- | --- | --- |
| **Le téléphone rattrape l’ordinateur** | Un téléphone suffit, sans ordinateur | Trouver des proxys gratuits, ouvrir les sites indispensables, utiliser Telegram sans serveur et prendre en charge les téléphones à processeur 32 bits. |
| **Téléviseur** | Ouvrir les vidéos et les applications indisponibles dans votre pays | Adapter Workbench VPN à Android TV et Google TV, avec une télécommande. Pour les autres téléviseurs, passer par un routeur ou un ordinateur. |
| **PlayStation, Xbox, Nintendo Switch** | Impossible d’installer un VPN sur une console | Un ordinateur ou un téléphone partage une connexion déjà protégée. Nous testerons aussi les jeux : latence, chat vocal et type de NAT. |
| **Routeur** | Tout configurer une fois pour toute la maison | Préparer un paquet OpenWrt avec le même bouton, puis pour d’autres routeurs. |
| **Notre propre application pour iPhone et Apple TV** | Éviter de chercher d’autres applications | Il faut un compte développeur Apple payant. |
| **Extension de navigateur** | Pour les ordinateurs où l’installation de programmes est interdite | Chrome, Firefox et Edge, avec un bouton et une liste de sites. |
| **Mode jeu** | Réduire la latence et garder le chat vocal | Choisir un serveur selon la latence et les pertes, prendre en charge UDP et vérifier la connexion avant de lancer le jeu. |
| **Liste vérifiée toutes les heures** | Trouver un proxy qui fonctionne en quelques secondes | Un serveur du projet vérifie les listes publiques et transmet un résultat signé à l’application. Le trafic de personne ne passe par ce serveur. |
| **Carte des solutions qui fonctionnent selon les endroits** | Savoir à l’avance ce qui peut fonctionner avec votre opérateur | Des témoignages volontaires, sans adresse ni nom, regroupés par pays. |
| **Serveur familial** | Un serveur pour vos proches, sans rien configurer chez eux | Une invitation par lien, des limites et une nouvelle adresse si l’ancienne est bloquée. |
| **Magasins d’applications** | Installer en une étape | F-Droid, Google Play, Microsoft Store et Homebrew. |
| **Audit de sécurité indépendant** | Pouvoir faire confiance sur la base de faits | Un audit externe du VPN et de l’application Android, avec un rapport public. |

Ce sont des projets, pas des promesses : aucune date n’est fixée et l’ordre peut changer. [Proposer une idée ou prendre une tâche](https://github.com/DavidVoitenko/proxy-workbench/issues).

## Ce que nous terminons en ce moment

[Suivi interactif en russe](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [À vérifier](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) · [En cours](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) · [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

[Русский](next.md#ru) · [Fonctions actuelles](../program/manual.en.md) · [Télécharger](https://github.com/DavidVoitenko/proxy-workbench#download)

| Domaine | Étapes à venir |
| --- | --- |
| Internet ouvert | Tester les moyens de contourner les blocages et l’assistant pour les réseaux à liste blanche, là où les blocages sont réels, puis recueillir les retours des opérateurs. |
| Téléphones et modems | Tester l’application Android, le transfert de clés vers un iPhone et le changement d’adresse du modem sur de vrais appareils. |
| Windows, Mac et Linux | Tester le proxy système, le DNS chiffré et le tunnel système sur différents ordinateurs, y compris après la veille et un changement de réseau. |
| Installation et mises à jour | Signer les applications Windows et Mac et publier les paquets WinGet et PyPI. |
| Proxys privés et services cloud | Vérifier les changements d’adresse et les estimations de coût avec de vrais comptes chez les fournisseurs. |
| Code | Ranger les modules dans des dossiers sans modifier leur comportement. |

Les dates de sortie ne sont pas encore fixées. Certaines fonctions sont déjà disponibles sur certains systèmes. Les conditions et les résultats des vérifications figurent dans la [liste détaillée des exigences](implementation.ru.md). Les tâches reportées et les limites du produit y sont indiquées séparément. Aucune sortie n’est prévue pour celles-ci pour le moment.

<details markdown="1">
<summary>Toutes les propositions et les résultats des vérifications</summary>

- [Fonctions principales et installation](roadmap.ru.md)
- [Intégrations, importation et fournisseurs](roadmap-2.ru.md)
- [Réseaux, VPN et appareils mobiles](vpn-roadmap.ru.md)

</details>
