---
layout: guide
lang: fr
title: "Configurer votre propre serveur"
description: "Louez un petit serveur à l’étranger, et l’application en fait votre passage personnel vers internet."
entrance: open
order: 8
---

# Configurer votre propre serveur

[English](own-server.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Il vous faut une version plus récente que la 3.3.3.** Le numéro est écrit en bas de la page de l’application. Si la [liste des versions](https://github.com/DavidVoitenko/proxy-workbench/releases) ne propose rien de plus récent, ces boutons n’existent pas encore dans l’application.
<!-- {% endcomment %} -->

Vous louez un petit serveur dans un autre pays, et l’application le configure. Personne d’autre ne l’utilise.

> **C’est plus difficile que dans les autres guides.** Il faut taper deux commandes et payer un hébergeur, c’est-à-dire une société qui loue des serveurs. Vous n’avez jamais ouvert de terminal ? Demandez à quelqu’un qui l’a déjà fait de s’asseoir à côté de vous.

**Le bouton qu’il vous faut : Configurer le serveur**

## Que faire

1. Ouvrez le Terminal sur un Mac, ou PowerShell sous Windows. Tapez `ssh-keygen -t ed25519` et appuyez sur Entrée jusqu’à ce qu’il n’y ait plus de questions. Cela crée un fichier de clé qui remplace un mot de passe. Si on vous demande s’il faut écraser un fichier (« overwrite »), tapez `n` : vous avez déjà une clé.
2. Tapez `cat ~/.ssh/id_ed25519.pub`. Vous voyez une ligne qui commence par `ssh-ed25519`. Copiez-la.
3. Commandez le plus petit serveur proposé à l’étranger, avec **Debian** ou **Ubuntu**. Regardez d’abord le prix par mois et vérifiez si l’hébergeur accepte votre carte. Payez au mois, pas à l’année. Collez la ligne là où l’hébergeur vous demande une clé SSH.
4. Dans Proxy Workbench, choisissez **Internet ouvert**, puis **Plus** en bas et **Votre propre serveur**.
5. Collez l’adresse du nouveau serveur dans **Adresse du serveur**. Dans **Fichier de clé SSH sur cet ordinateur**, tapez `~/.ssh/id_ed25519`.
6. Dans **Site de couverture**, tapez l’adresse d’un grand site étranger qui s’ouvre chez vous. Les curieux le verront à la place de votre serveur.
7. Cliquez sur **Voir ce qui va changer**. Vous voyez la liste des changements et l’empreinte du serveur.
8. Comparez l’empreinte avec celle qu’affiche le site de l’hébergeur. Elle est différente ? Arrêtez-vous là.
9. Cliquez sur **Configurer le serveur** et attendez les mots **C’est fait**.
10. Cliquez sur **Se connecter** en haut.

<!-- screenshot: ../assets/screenshots/open/own-server-review.fr.png | alt: La liste des changements sur le serveur et son empreinte -->

- Le fichier `id_ed25519` donne accès à votre serveur. Ne l’envoyez jamais à personne.
- L’hébergeur sait qui paie le serveur.
- Une adresse peut être bloquée plus tard, et personne ne peut promettre le contraire.

## Si ça n’a pas marché

- **« Impossible de travailler avec le serveur ».** Vérifiez l’adresse. Certains hébergeurs utilisent un autre nom que `root`, par exemple `ubuntu` : tapez-le dans **Utilisateur**.
- **Vous n’avez reçu qu’un mot de passe.** Ouvrez la console du serveur sur le site de l’hébergeur et identifiez-vous. Lancez cette commande en mettant votre ligne de l’étape 2 à la place de `LINE` : `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Le site de l’hébergeur n’affiche pas d’empreinte.** Dans la même console, lancez `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **« Ce site de couverture ne convient pas ».** Tapez l’adresse d’un autre grand site.
- **Ça marchait, puis ça s’est arrêté.** Cliquez sur **Vérifier le serveur**. Si le serveur fonctionne, son adresse est peut-être bloquée : demandez-en une autre à l’hébergeur.
- **Vous n’en avez plus besoin.** Cliquez sur **Retirer du serveur**. Supprimez ensuite le serveur sur le site de l’hébergeur, sinon vous continuerez à payer.

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
