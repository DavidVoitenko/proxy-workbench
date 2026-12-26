---
layout: guide
lang: fr
title: "Transmettre l’application sans internet"
description: "Apportez l’application et vos serveurs à un proche : par Wi-Fi, avec des codes ou sur une clé USB."
entrance: open
order: 15
---

# Transmettre l’application sans internet

[English](without-internet.md)

L’autre personne ne peut pas ouvrir la page de téléchargement. Donnez-lui l’application et des serveurs qui fonctionnent.

> **Quelqu’un vous donne l’application ?** Acceptez-la uniquement d’une personne que vous connaissez. Un programme reçu d’un inconnu peut tout faire sur votre appareil.

**Le bouton qu’il vous faut : Partager l’application**

## Vous êtes dans la même pièce : par Wi-Fi

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Cliquez sur **Toutes les méthodes et réglages**, puis sur **Partager l’application**.
   Ouvrez **GitHub ne s’ouvre pas ?** et cliquez sur **Transmettre sans Internet**.
3. Dans **Ajouter l’application pour**, choisissez le système de l’autre appareil.
4. Cliquez sur **Partager par Wi-Fi**. Un code QR et un numéro s’affichent.
5. L’autre personne se connecte au même Wi-Fi, pointe l’appareil photo vers le code QR et ouvre la page. Le navigateur peut signaler un problème de certificat : c’est normal, la page se trouve sur votre ordinateur. Elle saisit ensuite le numéro.
6. Elle télécharge l’application depuis cette page et l’ouvre.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Un code et un numéro à saisir sur l’autre appareil" width="440">

C’est plus rapide depuis un téléphone Android : touchez **Plus**, puis **Partager l’application**, **GitHub ne s’ouvre pas ?** et **Partager par Wi-Fi**. Le Wi-Fi n’a pas besoin d’internet : le point d’accès d’un téléphone suffit.

## Vous l’apportez sur une clé USB

1. Téléchargez l’application pour l’autre ordinateur depuis la [page de téléchargement](https://proxyworkbench.com/download.fr.html). [Vérifiez sa somme de contrôle](../program/download-warnings.md#step-2-compare-the-checksum), puis copiez le fichier sur la clé.
2. Ouvrez Proxy Workbench, choisissez **Internet**, puis **Toutes les méthodes et réglages** et **Partager l’application**. Ouvrez **GitHub ne s’ouvre pas ?**, cliquez sur **Transmettre sans Internet** et choisissez les serveurs dans **Quels serveurs donner**.
3. Cliquez sur **Créer un fichier**. Un fichier dont le nom se termine par `.pwopen` et un mot de passe s’affichent.
4. Copiez ce fichier sur la clé. Notez le mot de passe sur papier et gardez-le à part.
5. Sur l’autre ordinateur, copiez les deux fichiers de la clé et [ouvrez l’application sans risque](../program/download-warnings.md#step-3-open-the-file).
6. Dans l’application, ouvrez le même emplacement : **Partager l’application → GitHub ne s’ouvre pas ? → Transmettre sans Internet**. Cliquez sur **On m’a donné un fichier**, choisissez le fichier qui se termine par `.pwopen` et saisissez le mot de passe.
7. Cliquez sur **Vérifier le fichier**, puis sur **Ajouter les serveurs et enregistrer les fichiers**. Cliquez ensuite sur **Se connecter**.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: Le fichier est enregistré et l’application affiche son mot de passe -->

**À savoir.** La personne qui reçoit vos serveurs les utilise comme vous. Ne les transmettez qu’à des personnes de confiance.

## Si ça n’a pas marché

- **Vous ne trouvez pas le fichier enregistré.** Cliquez sur **Copier** à côté de son chemin. Sur Mac, dans le Finder, appuyez sur Cmd+Shift+G et collez le chemin. Sur Windows, collez-le dans la barre d’adresse d’un dossier, effacez le nom du fichier à la fin et appuyez sur Entrée.
- **L’autre ordinateur indique qu’un élément de l’application manque.** Un antivirus l’a probablement supprimé : [voici quoi faire](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Ou cliquez sur **Le prendre dans un fichier** et choisissez le fichier `.pwopen`, si vous aviez ajouté l’application pour ce système.
- **Le mot de passe ne fonctionne pas.** Comparez-le au papier, groupe par groupe. Il ne contient jamais les lettres I, L, O ou U.
- **Le navigateur signale un problème de certificat pour la page.** C’est normal : la page se trouve sur votre ordinateur. Comparez le numéro.
- **L’autre personne a un iPhone.** Consultez [Connecter un iPhone](phone-iphone.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
