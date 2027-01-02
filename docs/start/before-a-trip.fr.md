---
layout: guide
lang: fr
title: "Se préparer avant un voyage"
description: "Enregistrez l’application, une réserve de serveurs et des fichiers hors ligne tant que votre connexion habituelle fonctionne."
entrance: open
order: 35
---

# Se préparer avant un voyage

[English](before-a-trip.md)

Vous partez en voyage là où la page de téléchargement ou vos serveurs habituels risquent d’être bloqués : vous voulez donc préparer l’application et des serveurs qui fonctionnent avant le départ.

## Créer une trousse de voyage en un clic

1. Ouvrez **Outils** et cliquez sur **Trousse de voyage**.
2. Choisissez votre pays de destination, le format de sortie (**Archive ZIP** ou **Dossier**), les installateurs dont vous avez besoin (Windows, Mac, Linux, Android), et laissez **Ajouter les fichiers de configuration pour iPhone** coché si vous emportez un iPhone.
3. Cliquez sur **Afficher la taille et le contenu**. L’application indique la taille totale, le volume à télécharger et la méthode de vérification avant de télécharger quoi que ce soit. Les installateurs déjà vérifiés sur cet ordinateur sont réutilisés sans nouveau téléchargement.
4. Cliquez sur **Créer la trousse**. L’application :
   - enregistre des listes de serveurs récentes et signées (`servers/`) donnant priorité au pays choisi, ainsi qu’un fichier chiffré `.pwopen` (le mot de passe s’affiche à part et n’est **pas** enregistré dans la trousse) ;
   - télécharge les installateurs choisis, les compare aux sommes de contrôle SHA-256 de la version publiée et vérifie le type de chaque fichier (`installers/`) ;
   - ajoute les profils iPhone (`iphone/` : JSON sing-box et YAML Clash) ;
   - rédige un court mémo dans votre langue (`README-<lang>.html` et `README-<lang>.txt`) ainsi que `SHA256SUMS.txt`.
5. Notez le mot de passe `.pwopen` à part sur papier et copiez le dossier ou l’archive ZIP sur une clé USB ou un téléphone.

Le même outil fonctionne en ligne de commande (remplacez `XX` par un code pays ISO à deux lettres) :

```sh
proxy-workbench unblock tripkit plan XX --platform windows-x64 --format zip --lang en
proxy-workbench unblock tripkit build XX --platform windows-x64 --format zip --lang en --yes
proxy-workbench unblock tripkit verify path/to/kit.zip
```

Si vous avez déjà un fichier `.pwpack` ([Transmettre l’application sans internet](without-internet.fr.md)), ajoutez `--pack file.pwpack` pour créer la trousse sans rien télécharger de nouveau.

## Étapes manuelles

1. Mettez à jour Proxy Workbench sur votre ordinateur et sur votre téléphone Android tant que vous avez une connexion normale. Enregistrez l’installateur sur une clé USB ou sur votre téléphone depuis la [page de téléchargement](https://proxyworkbench.com/download.fr.html) et [comparez sa somme de contrôle](../program/download-warnings.md).
2. Ouvrez **Internet → Pays** (sur Android : **Pays**), vérifiez quelques pays qui pourraient vous servir et touchez l’étoile sur les serveurs qui fonctionnent pour que l’application les essaie en premier ([Choisir un pays](choose-country.fr.md)).
3. Constituez une réserve sur un Wi-Fi normal : sur ordinateur, cliquez une fois sur **Se connecter** et autorisez les serveurs gratuits avec **Compris, se connecter** pour que l’application enregistre jusqu’à 200 serveurs ; sur Android, ouvrez **Plus → Réseaux restreints** et touchez **Préparer** ([Seuls les sites autorisés s’ouvrent](allowed-sites-only.fr.md)).
4. Si vous avez votre propre serveur, ajoutez-le sous **J’ai déjà un proxy** et vérifiez qu’il se connecte ([Connecter son serveur](i-have-a-key.fr.md)). Les serveurs gratuits apparaissent et disparaissent et ne sont pas sûrs pour les mots de passe ou la banque.
5. Créez un fichier de sauvegarde `.pwopen` hors ligne dans **Toutes les méthodes et réglages → Partager l’application → GitHub ne s’ouvre pas ? → Donner l’application sans internet → Créer un fichier**, et notez le mot de passe à part sur papier ([Transmettre l’application sans internet](without-internet.fr.md)).
6. Si vous voulez une protection automatique sur le Wi-Fi des cafés et des hôtels, ouvrez **Toutes les méthodes et réglages → Choisir les sites passant par la connexion → Réseaux inconnus** et activez **Activer le VPN sur les réseaux que je n’ai pas marqués comme les miens**. Avant de partir, vérifiez les règles locales ([Un VPN est-il légal là où vous vivez ?](is-vpn-legal.fr.md)).

## Si ça n’a pas marché

- **La réserve est vide ou dépassée.** Autorisez une fois les serveurs gratuits sur un Wi-Fi normal depuis un ordinateur, ou touchez de nouveau **Préparer** sur Android avant de partir.
- **La page de téléchargement ne s’ouvre pas à l’arrivée.** Installez l’application depuis votre clé USB ou votre fichier `.pwopen`, ou partagez-la depuis un deuxième appareil en Wi-Fi ([Transmettre l’application sans internet](without-internet.fr.md)).
- **Votre destination limite l’usage des VPN.** Vérifiez d’abord la législation locale et gardez l’application éteinte là où c’est nécessaire ([Un VPN est-il légal là où vous vivez ?](is-vpn-legal.fr.md)).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
