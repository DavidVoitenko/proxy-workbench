---
layout: guide
lang: fr
title: "Transmettre l’application et les clés sans internet"
description: "Apportez l’application et vos clés sur un autre ordinateur avec une clé USB."
entrance: open
order: 11
---

# Transmettre l’application et les clés sans internet

[English](without-internet.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Il vous faut une version plus récente que la 3.3.3.** Le numéro est écrit en bas de la page de l’application. Si la [liste des versions](https://github.com/DavidVoitenko/proxy-workbench/releases) ne propose rien de plus récent, ces boutons n’existent pas encore dans l’application.
<!-- {% endcomment %} -->

L’autre personne ne peut ouvrir ni la page de téléchargement, ni un message contenant une clé. Apportez-lui les deux sur une clé USB. Les clés de connexion voyagent dans un fichier protégé par un mot de passe.

> **Quelqu’un vous apporte une clé USB ?** Ne l’acceptez que d’une personne que vous connaissez. Un programme venu de la clé USB d’un inconnu peut faire n’importe quoi sur votre ordinateur. C’est à la personne qui l’apporte de vérifier d’abord l’application : voir l’étape 1.

**Le bouton qu’il vous faut : Créer un fichier**

## Sur votre ordinateur

1. Téléchargez l’application pour l’autre ordinateur, Windows ou Mac, depuis la [page de téléchargement](https://davidvoitenko.github.io/proxy-workbench/download.fr.html). [Comparez sa somme de contrôle](../download-warnings.md#step-2-compare-the-checksum) (en anglais) et copiez le fichier sur la clé USB.
2. Dans Proxy Workbench, choisissez **Internet ouvert**, puis **Le téléphone et les autres** et **Donner l’application et les clés sans internet**.
3. Dans **Quelles clés donner**, choisissez une clé, ou toutes celles qui fonctionnent.
4. Cliquez sur **Créer un fichier**. Vous voyez l’emplacement d’un fichier dont le nom se termine par `.pwopen`, et un mot de passe.
5. Copiez ce fichier sur la clé USB. Écrivez le mot de passe sur papier et gardez-le séparé de la clé USB.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.fr.png | alt: Le fichier avec les clés est enregistré et l’application affiche son mot de passe -->

## Sur l’autre ordinateur

1. Copiez l’application depuis la clé USB et [ouvrez-la en toute sécurité](../download-warnings.md#step-3-open-the-file) (en anglais). Copiez aussi le fichier `.pwopen`.
2. Allez au même endroit dans l’application et cliquez sur **On m’a donné un fichier**.
3. Cliquez sur le champ **Le fichier qu’on vous a donné (.pwopen)** et choisissez le fichier.
4. Tapez le mot de passe. Cliquez sur **Vérifier le fichier**, puis sur **Ajouter les clés et enregistrer les fichiers**.
5. Cliquez sur **Se connecter**.

La première connexion télécharge tout de même environ 20 Mo depuis GitHub : cet ordinateur a donc besoin, une fois, d’un réseau sans blocage.

## Si ça n’a pas marché

- **Vous ne trouvez pas le fichier enregistré.** Son dossier est peut-être caché. Cliquez sur **Copier** à côté du chemin. Sur un Mac, appuyez sur Cmd+Maj+G dans le Finder et collez. Sous Windows, collez le chemin dans la barre d’adresse d’un dossier, effacez le nom du fichier à la fin et appuyez sur Entrée.
- **« Le composant de connexion ne s’est pas téléchargé ».** GitHub est bloqué là-bas. Connectez cet ordinateur une fois à un autre réseau, par exemple chez un ami.
- **Le mot de passe ne convient pas.** Comparez-le avec le papier, groupe par groupe. Il ne contient jamais les lettres I, L, O ni U.
- **Les deux appareils sont dans la même pièce.** **Partager par Wi-Fi** fait la même chose sans clé USB.
- **L’autre personne a un téléphone.** Copiez le fichier pour Android sur le téléphone avec un câble. L’application [fonctionne sans clé](phone-android.fr.md). Une clé pour un iPhone tient dans [un code sur votre écran](phone-iphone.fr.md).

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
