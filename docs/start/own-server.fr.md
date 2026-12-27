---
layout: guide
lang: fr
title: "Configurer votre propre serveur"
description: "Louez un petit serveur et l’application en fait un VPN réservé à votre usage."
entrance: expert
order: 31
---

# Configurer votre propre serveur

[English](own-server.md)

Pour les utilisateurs avertis. Vous louez un petit serveur dans un autre pays et l’application le configure. Personne d’autre ne l’utilise : la vitesse est pour vous seul.

> **C’est plus difficile que les autres guides.** Vous devrez saisir deux commandes et payer un hébergeur, c’est-à-dire une entreprise qui loue des serveurs. Vous n’avez jamais ouvert de terminal ? Demandez à quelqu’un de rester près de vous.

**Le bouton qu’il vous faut : Configurer le serveur**

## D’abord, louez le serveur

1. Ouvrez Terminal sur Mac ou PowerShell sur Windows. Saisissez `ssh-keygen -t ed25519` et appuyez sur Entrée jusqu’à ce que les questions s’arrêtent. Cela crée un fichier qui vous permettra d’ouvrir le serveur sans mot de passe. Si l’on vous demande de remplacer un fichier, saisissez `n` : vous en avez déjà un.
2. Saisissez `cat ~/.ssh/id_ed25519.pub`. Une ligne commençant par `ssh-ed25519` s’affiche. Copiez-la.
3. Commandez le plus petit serveur possible à l’étranger, avec **Debian** ou **Ubuntu**. Vérifiez d’abord le prix mensuel et payez au mois, pas à l’année. Collez la ligne à l’endroit où l’on vous demande une clé SSH.

## Ensuite, laissez l’application le configurer

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Cliquez sur **Toutes les méthodes et réglages**, puis sur **Pour les utilisateurs avertis** et **Configurer mon propre serveur**.
3. Collez l’adresse du nouveau serveur dans **Adresse du serveur**. Dans **Fichier de clé SSH sur cet ordinateur**, saisissez `~/.ssh/id_ed25519`.
4. Dans **Site de couverture**, saisissez l’adresse d’un grand site étranger accessible depuis chez vous. Les autres le verront à la place de votre serveur.
5. Cliquez sur **Voir ce qui va changer**. Comparez l’empreinte avec celle du site de l’hébergeur. Elles sont différentes ? Arrêtez-vous là.
6. Cliquez sur **Configurer le serveur** et attendez le message **Terminé**.
7. Cliquez sur **Se connecter**.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: La liste des changements prévus sur le serveur et son empreinte -->

**À savoir.** L’hébergeur sait qui paie, et l’adresse peut être bloquée plus tard. Le fichier `id_ed25519` permet d’ouvrir votre serveur : ne l’envoyez jamais à personne.

## Si ça n’a pas marché

- **« Impossible de travailler avec le serveur. »** Vérifiez l’adresse. Certains hébergeurs utilisent un autre nom que `root`, par exemple `ubuntu` : saisissez-le dans **Utilisateur**.
- **Vous n’avez reçu qu’un mot de passe.** Ouvrez la console du serveur sur le site de l’hébergeur et connectez-vous. Exécutez cette commande en remplaçant `LINE` par votre ligne : `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Le site de l’hébergeur n’affiche pas d’empreinte.** Dans la même console, exécutez `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **« Ce site de couverture ne convient pas. »** Saisissez l’adresse d’un autre grand site.
- **Ça a fonctionné, puis ça s’est arrêté.** Cliquez sur **Vérifier le serveur**. S’il fonctionne, son adresse est peut-être bloquée : demandez-en une autre à l’hébergeur.
- **Vous n’en avez plus besoin.** Cliquez sur **Retirer du serveur**. Supprimez ensuite le serveur sur le site de l’hébergeur, sinon vous continuerez à payer.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
