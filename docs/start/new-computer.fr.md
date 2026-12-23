---
layout: guide
lang: fr
title: "Passer à un nouvel ordinateur"
description: "Un seul dossier contient vos proxys, réglages et résultats. Copiez-le pour reprendre là où vous en étiez."
entrance: open
order: 12
---

# Passer à un nouvel ordinateur

[English](new-computer.md)

Vos proxys, serveurs, réglages et résultats sont dans un seul dossier. Copiez-le pour reprendre là où vous en étiez.

## Que faire

1. Sur l’ancien ordinateur, quittez l’application : sur Mac, depuis le menu près de l’horloge ; sur Windows, avec **Quit Proxy Workbench** dans le menu Démarrer. Fermer sa fenêtre ne suffit pas.
2. Ouvrez le dossier indiqué dans le tableau ci-dessous, puis remontez d’un niveau. Copiez tout le dossier `proxy-workbench` sur une clé USB.
3. Sur le nouvel ordinateur, [téléchargez l’application](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [préparez-la](../program/download-warnings.md#if-your-system-warns-about-a-download), mais ne la lancez pas encore.
4. Placez le dossier `proxy-workbench` à l’endroit indiqué dans le tableau.
5. Lancez l’application. Vos proxys et réglages sont là. Cliquez sur **Se connecter**.
6. Supprimez la copie sur la clé USB.

| Système | Emplacement du dossier | Comment l’ouvrir |
| --- | --- | --- |
| Windows | `%LOCALAPPDATA%\proxy-workbench` | Collez la ligne dans la barre d’adresse de n’importe quel dossier et appuyez sur Entrée |
| Mac | `~/Library/Application Support/proxy-workbench` | Dans le Finder, appuyez sur Cmd+Maj+G et collez la ligne |
| Linux | À côté du fichier AppImage, avec le même nom suivi de `.profile` | Copiez ensemble le fichier et ce dossier |

**À savoir.** Le dossier contient vos liens et vos mots de passe. Ne l’envoyez pas par mail et ne laissez pas traîner la clé USB.

## Si ça n’a pas marché

- **Ce dossier n’existe pas.** Vous utilisez la version portable pour Windows ? Ses données sont dans le dossier `data`, à côté du programme : copiez celui-ci. Ou vous aviez choisi un autre emplacement : l’application l’indique sous **Fonctionnement**.
- **L’application est vide sur le nouvel ordinateur.** Le dossier n’est pas au bon endroit, ou il se trouve dans un autre dossier du même nom. Quittez l’application, vérifiez avec le tableau et recommencez.
- **L’application vous redemande vos identifiants.** Ceux que le système conserve lui-même restent sur l’ancien ordinateur. Saisissez-les à nouveau.

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
