---
layout: guide
lang: fr
title: "J’ai une clé : comment me connecter"
description: "Collez la clé qu’on vous a donnée, cliquez sur un seul bouton et ouvrez les sites bloqués."
entrance: open
order: 2
---

# J’ai une clé : comment me connecter

[English](i-have-a-key.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Il vous faut une version plus récente que la 3.3.3.** Le numéro est écrit en bas de la page de l’application. Si la [liste des versions](https://github.com/DavidVoitenko/proxy-workbench/releases) ne propose rien de plus récent, ces boutons n’existent pas encore dans l’application.
<!-- {% endcomment %} -->

Une clé est une ligne de texte qui permet à votre ordinateur d’utiliser un serveur dans un autre pays. Les sites bloqués s’ouvrent alors en passant par ce serveur. La clé vous vient d’un service VPN, d’un ami ou de [votre propre serveur](own-server.fr.md).

**Le bouton qu’il vous faut : Se connecter**

## Que faire

1. Ouvrez Proxy Workbench et choisissez **Internet ouvert** à gauche. La première fois, cliquez sur **Ouvrir des sites bloqués**. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la en toute sécurité](../download-warnings.md#if-your-system-warns-about-a-download) (en anglais).
2. Copiez toute la clé, de la première à la dernière lettre. Elle commence par `vless://`, `ss://`, `trojan://` ou quelque chose de semblable.
3. Collez-la dans le grand champ et cliquez sur **Ajouter une clé**. Un gros bouton vert apparaît. Un proxy convient aussi, tel que le vendeur l’a écrit : `adresse:port:identifiant:mot de passe`, un tableau ou des lignes comme « Login : … ».
4. Cliquez sur ce bouton. Il indique **Se connecter**. La première fois, il indique **Télécharger et se connecter** : l’application télécharge un composant qui lui manque encore, environ 20 Mo. C’est normal.
5. Attendez le message **Connecté. Vous pouvez ouvrir des sites**.
6. Ouvrez le site qui ne s’ouvrait pas avant.

<!-- screenshot: ../assets/screenshots/open/key-connected.fr.png | alt: L’application indique : Connecté. Vous pouvez ouvrir des sites -->

**Vous avez fini ? Cliquez toujours sur Se déconnecter.** Tant que vous êtes connecté, l’application modifie les réglages réseau de l’ordinateur. Si internet ne marche plus après un plantage ou une coupure de courant, ouvrez l’application : elle remet les réglages en place. Si vous voyez **Rétablir les réglages**, cliquez dessus. Prenez ce paragraphe en photo : sans internet, vous ne pourrez plus le lire. Vous avez fermé l’application sans vous déconnecter ? Au prochain démarrage, elle se reconnecte toute seule.

> Le propriétaire du serveur peut voir quels sites vous ouvrez. N’utilisez que des clés venant de personnes et de services de confiance.
>
> Ce projet ne vend pas de clés et n’en envoie pas. Pour vous donner une clé, personne n’a besoin d’un code reçu par SMS ni du mot de passe de votre banque. Si quelqu’un vous les demande, c’est un escroc.

## Si ça n’a pas marché

- **On vous a donné un lien qui commence par `https://`.** Si on vous l’a donné comme clé, c’est un abonnement : collez-le de la même façon, il donne plusieurs clés d’un coup. L’adresse d’un site ordinaire ne convient pas ici.
- **« Cela ne ressemble pas à une clé ».** Il manque une partie de la ligne. Copiez-la de nouveau.
- **« Aucune clé n’a répondu ».** Le serveur est éteint ou bloqué. Demandez une autre clé ou [cherchez ce que le réseau bloque](site-does-not-open.fr.md).
- **« Le composant de connexion ne s’est pas téléchargé ».** Il vient de GitHub, que votre réseau bloque peut-être. Essayez un autre réseau, par exemple l’internet mobile de votre téléphone.
- **Le Mac demande votre mot de passe.** Certains Mac le font avant de changer leurs réglages réseau. Cette fenêtre est celle du système, et l’application ne voit pas le mot de passe.
- **Le site d’une banque ou d’un service public refuse de s’ouvrir.** Cliquez sur **Se déconnecter** le temps de l’utiliser. Pour éviter cela la prochaine fois, ouvrez **Clés et réglages**, puis **Quels sites passent par la connexion**. Choisissez **Tous sauf**, tapez le site et cliquez sur **Enregistrer**.
- **Un programme n’ouvre toujours rien.** Le mot « Connecté » concerne les navigateurs et la plupart des programmes. Certains ignorent les réglages de l’ordinateur et vont sur internet sans passer par la clé, comme avant. Ouvrez **Détails**, copiez l’**Adresse locale** et collez-la dans les réglages de proxy de ce programme.

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
